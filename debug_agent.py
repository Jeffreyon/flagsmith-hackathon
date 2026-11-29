import sys
# Force reload of agent module
if 'agent' in sys.modules:
    del sys.modules['agent']
if 'common' in sys.modules:
    del sys.modules['common']

from agent import Agent
from common import patch_feature_state

patch_feature_state('agent.prompt.version', value='v1_good')
a = Agent()
print(f'Agent version: {a.version}')
print(f'Agent state: {a.state}')

# Test the handle method
r = a.handle('I would like a burger')
print(f'After "I would like a burger": state={a.state}, reply={r[:80]}...')

r = a.handle('I would like a parfait')
print(f'After "I would like a parfait": state={a.state}, reply={r[:80]}...')