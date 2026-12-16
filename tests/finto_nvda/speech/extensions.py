class _Filtro:
	def __init__(self): self.h = []
	def register(self, f): self.h.append(f)
	def unregister(self, f): self.h.remove(f)
	def apply(self, seq):
		for f in self.h: seq = f(seq)
		return seq
filter_speechSequence = _Filtro()
