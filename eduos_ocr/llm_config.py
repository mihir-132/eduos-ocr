"""Independent local LLM configuration; does not change OCR settings."""
from dataclasses import dataclass

MODELS = {'qwen3:1.7b': ('8f68893c685c', False), 'qwen3:4b': ('359d7dd4bcda', True)}

@dataclass(frozen=True)
class LLMSettings:
    timeout: int = 180
    attempts: int = 3
    num_ctx: int = 4096
    num_predict: int = 1024
    temperature: float = 0.3
    keep_alive: str = '10m'
    def __post_init__(self):
        if not 1 <= self.attempts <= 3 or self.timeout <= 0 or self.num_ctx < 1024 or not 0 < self.num_predict < self.num_ctx or not 0 <= self.temperature <= 1:
            raise ValueError('Invalid LLM settings')


GENERATION_POLICY_VERSION = '1.1'

def attempt_options(settings, model, index, previous_error=None):
    thinking = MODELS[model][1]
    ctx = max(settings.num_ctx, 8192) if thinking else settings.num_ctx
    budget = max(settings.num_predict, 4096) if thinking else settings.num_predict
    if previous_error == 'truncated':
        budget = min(ctx - 512, budget + (1024 if thinking else 512) * index)
    return {'num_ctx':ctx, 'num_predict':budget, 'temperature':settings.temperature if index == 0 else 0.2, 'seed':42+index, 'repeat_penalty':1.1 if index else 1.05}
