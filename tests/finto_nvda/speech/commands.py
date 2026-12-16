class IndexCommand:
	def __init__(self, index): self.index = index
class CharacterModeCommand:
	def __init__(self, state): self.state = state
class BreakCommand:
	def __init__(self, time=0): self.time = time
class PitchCommand:
	def __init__(self, multiplier=1, offset=0): self.multiplier = multiplier; self.offset = offset
class LangChangeCommand:
	def __init__(self, lang): self.lang = lang
