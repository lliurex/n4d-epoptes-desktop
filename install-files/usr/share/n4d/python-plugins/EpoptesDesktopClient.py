import subprocess
import os
import threading
import time
import socket
import shutil
import xmlrpc.client
import ssl

import n4d.responses


from hashlib import md5
from mmap import mmap, ACCESS_READ

class EpoptesDesktopClient:
	
	def __init__(self):
		
		self.epoptes_certificate="/etc/epoptes/server.crt"
		self.current_md5=None
		self.cert_ready_timestamp=None
		self.server_name="server"
		self.master_n4d_id=None
			
		self.default_timeout=15
		self.server_retest_timeout=60*2
		
		if not os.path.exists("/etc/epoptes"):
			os.makedirs("/etc/epoptes/")
		
		# unless we come up with something better
		# best idea is to remove certificate if it exists on initialization
		
		#if os.path.exists(self.epoptes_certificate):
		#	os.remove(self.epoptes_certificate)
		
		# remote logic is more solid now. Lets try to avoid deleting current certificate
		# remote steps are more reliable right now
		
	#def init
	
	def startup(self,options):
		
		# if there is a certificate and it is valid
		# we should try to avoid restarting epoptes-client service
		# main loop will check if server's cert is the same as 
		# client current one
		# if os.path.exists(self.epoptes_certificate):
		#	self.current_md5=self.get_certificate_md5()
		#	self.cert_ready_timestamp=int(time.time())
		
		self.main_loop()
		
	#def startup
	
	def get_server_n4d_id(self):
		
		context=ssl._create_unverified_context()
		n4d=xmlrpc.client.ServerProxy("https://%s:9779"%self.server_name,allow_none=True,context=context)
		
		for t in range(0,10):
	
			try:
				ret=n4d.get_n4d_id()
				return ret["return"]
				
			except:
				time.sleep(1)
				
		return None
		
	#def get_server_n4d_id


	def get_certificate_timestamp(self):
		
		return n4d.responses.build_successful_call_response(self.cert_ready_timestamp)
		
	#def get_certificate_timestamp
	
	
	def main_loop(self):
		
		t=threading.Thread(target=self._main_loop)
		t.daemon=True
		t.start()
		
	#def main_loop
	
	def _main_loop(self):
		
		# If None there is no certificate, else, there is one
		# If current md5 is equal to remote certificate
		# we should avoid restarting epoptes-client 
		
		self.current_md5=self.get_certificate_md5()
		if os.path.exists(self.epoptes_certificate):
			self.cert_ready_timestamp=int(time.time())
			self.master_n4d_id = self.get_server_n4d_id()
		
		while True:
			
			timeout=self.default_timeout
			
			if self.is_server_available():
				if self.current_md5==None:
					if self.configure_epoptes():
						timeout=self.server_retest_timeout
						self.master_n4d_id = self.get_server_n4d_id()
				else:
					if self.check_remote_certificate():
						timeout=self.server_retest_timeout
						master_n4d_id=self.get_server_n4d_id()
						# n4d might have restarted but we dont need
						# to reconfigure epoptes
						'''
						if master_n4d_id != self.master_n4d_id:
							if self.configure_epoptes():
								self.master_n4d_id=master_n4d_id
						'''
						# but it might be a good idea to restart it
						if master_n4d_id != self.master_n4d_id:
							timeout=self.default_timeout
							self.restart_epoptes_client()
							
						self.master_n4d_id=master_n4d_id
						
						if not self.is_epoptes_alive():
							self.restart_epoptes_client()
						
					else:
						if self.configure_epoptes():
							timeout=self.server_retest_timeout
							self.master_n4d_id = self.get_server_n4d_id()

			time.sleep(timeout)	
		
	#def main_loop
	
	def is_server_available(self):
		
		timeout=2
		tries=10
		
		for t in range(0,tries):
			try:
				socket.gethostbyname(self.server_name)
				return True
			except:
				time.sleep(timeout)
				
		return False
		
	#def is_server_available
	
	def configure_epoptes(self):
		
		if self.get_epoptes_certificate():
			self.restart_epoptes_client()
			self.current_md5=self.get_certificate_md5()
			self.cert_ready_timestamp=int(time.time())
			
			return True
			
		return False
		
	#def configure_epoptes_certificate
	
	def check_remote_certificate(self):
		
		# stolen from epoptes-client
		
		tmp_path="%s.tmp"%self.epoptes_certificate
		
		for x in range(0,10):
			ret=os.system("openssl s_client -connect %s:789 </dev/null 2>/dev/null | sed '/-----BEGIN CERTIFICATE-----/,/-----END CERTIFICATE-----/!d' > %s.tmp"%(self.server_name,self.epoptes_certificate))
			if os.path.exists(tmp_path) and os.path.getsize(tmp_path) > 10:
				break
			time.sleep(2)
			
		if ret==0:
			
			if os.path.exists(tmp_path):
				if os.path.getsize(tmp_path) > 10: 
					cert=self.get_certificate_md5(tmp_path)
				else:
					cert = "CHECK_REMOTE_MD5_FAILED"
				os.remove(tmp_path)
			if cert == self.current_md5:
				return True			
				
		return False
		
	#def check_remote_certificate
	
	def get_epoptes_certificate(self):
		
		execute=False
		p=subprocess.Popen(["ps aux | grep 'epoptes-client -c' | wc -l"],shell=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
		output=p.communicate()[0]

		if type(output) is bytes:
			output=output.decode()

		try:
			t=int(output.strip("\n"))
			if t<=2:
				execute=True
		except:
			execute=False
			
		if execute:
			ret=os.system("epoptes-client -c")
			if ret==0:
				return True
			
		return False
		
	#def get_epoptes_certificate
	
	def get_certificate_md5(self,cert_path=None):
		
		if cert_path == None:
			cert_path = self.epoptes_certificate
		
		try:
			with open(cert_path) as file, mmap(file.fileno(), 0, access=ACCESS_READ) as file:
				return md5(file).hexdigest()
		except Exception as e:
			return None
			
	#def get_certificate_md5
	
	def restart_epoptes_client(self):
		
		print("Restarting epoptes...")
		os.system("systemctl restart epoptes-client")
		self.cert_ready_timestamp=int(time.time())
		
	#def restart_epoptes_client
	
	def is_epoptes_alive(self):
		
		ret = subprocess.run(["systemctl", "is-active", "--quiet", "epoptes-client"])
		return ret.returncode == 0
		
	#def is_epoptes_alive
	
	
if __name__=="__main__":
		edc=EpoptesDesktopClient()
		print(edc.get_certificate_md5())
