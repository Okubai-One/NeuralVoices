import threading
from collections import OrderedDict
class Notifica:
	def __init__(self): self.h = []
	def register(self, f): self.h.append(f)
	def unregister(self, f):
		if f in self.h: self.h.remove(f)
	def notify(self, **k):
		for f in list(self.h): f(**k)
synthIndexReached = Notifica()
synthDoneSpeaking = Notifica()
class VoiceInfo:
	def __init__(self, id, displayName, language=None):
		self.id = id; self.displayName = displayName; self.language = language
class _Meta(type):
	def __new__(m, nome, basi, ns):
		cls = super().__new__(m, nome, basi, ns)
		for k in list(ns):
			if k.startswith("_get_") or k.startswith("_set_"):
				p = k[5:]
				if not isinstance(cls.__dict__.get(p), property):
					setattr(cls, p, property(getattr(cls, "_get_" + p, None), getattr(cls, "_set_" + p, None)))
		return cls
class SynthDriver(metaclass=_Meta):
	@classmethod
	def VoiceSetting(cls): return "voice"
	@classmethod
	def RateSetting(cls): return "rate"
	@classmethod
	def RateBoostSetting(cls): return "rateBoost"
	@classmethod
	def PitchSetting(cls): return "pitch"
	@classmethod
	def VolumeSetting(cls): return "volume"
	def __init__(self): pass
	@property
	def availableVoices(self):
		if "_availableVoices" not in self.__dict__:
			self._availableVoices = self._getAvailableVoices()
		return self._availableVoices
	def terminate(self): pass
_corrente = [None]
def getSynth(): return _corrente[0]
