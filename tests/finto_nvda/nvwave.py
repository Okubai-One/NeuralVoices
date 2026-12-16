import threading, time, collections
class WavePlayer:
	"""Finto lettore: raccoglie l'audio PCM e chiama onDone quando 'finirebbe' la riproduzione."""
	ultimo = None
	def __init__(self, channels=1, samplesPerSec=22050, bitsPerSample=16, outputDevice=None, **k):
		self.rate = samplesPerSec
		self.velocita_simulazione = 1000.0  # riproduzione quasi istantanea
		self.pcm = bytearray()
		self.chunks = []  # (tempo di arrivo, byte)
		self.eventi = []
		self.q = collections.deque()
		self.lock = threading.Lock()
		self.attivo = True
		self.stop_n = 0
		self.idle_n = 0
		self.t = threading.Thread(target=self._corri, daemon=True)
		self.t.start()
		WavePlayer.ultimo = self
	def feed(self, data, size=None, onDone=None):
		with self.lock:
			if data:
				self.pcm += data
				self.chunks.append((time.perf_counter(), len(data)))
			self.q.append((len(data or b""), onDone))
	def _corri(self):
		while self.attivo:
			with self.lock:
				voce = self.q.popleft() if self.q else None
			if voce is None:
				time.sleep(0.002); continue
			n, cb = voce
			time.sleep(n / 2.0 / self.rate / self.velocita_simulazione)
			if cb:
				try: cb()
				except Exception: pass
	def idle(self): self.idle_n += 1
	def stop(self):
		with self.lock:
			self.q.clear(); self.stop_n += 1
	def pause(self, switch): pass
	def close(self): self.attivo = False
