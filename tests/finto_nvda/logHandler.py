import sys
class _Log:
	def _p(self, liv, m, exc_info=False):
		print("[NVDA %s] %s" % (liv, m), file=sys.stderr)
		if exc_info:
			import traceback; traceback.print_exc()
	def info(self, m, exc_info=False): self._p("info", m, exc_info)
	def warning(self, m, exc_info=False): self._p("warning", m, exc_info)
	def error(self, m, exc_info=False): self._p("ERROR", m, exc_info)
	def debug(self, m, exc_info=False): pass
	def debugWarning(self, m, exc_info=False): self._p("debugWarning", m, exc_info)
log = _Log()
