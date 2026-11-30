from copy import deepcopy

def _crud(store, operation, key, payload=None):
    if operation == 'register':
        if key in store: raise ValueError('duplicate synthetic key')
        store[key] = deepcopy(payload)
    elif operation == 'modify':
        if key not in store: raise KeyError(key)
        store[key] = deepcopy(payload)
    elif operation == 'delete':
        del store[key]
        return None
    elif operation != 'inquire':
        raise ValueError('unknown operation')
    return deepcopy(store[key])

# 機能ID: 0200155
def review(store, key, result):
    if result.get('審査結果') not in ('取下', '却下', '認定処分取消'):
        raise ValueError('approval is outside this rehearsal')
    store[key] = deepcopy(result)
    return deepcopy(store[key])

# 機能ID: 0200158
def newly_recognized(store):
    return [deepcopy(v) for v in store.values() if v.get('審査結果') == '認定']

