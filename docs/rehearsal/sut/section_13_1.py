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

# 機能ID: 0200504
def annual_return(store, operation, key, payload=None):
    return _crud(store, operation, key, payload)

# 機能ID: 0200262
def barcode(registry, token):
    if token not in registry: raise ValueError('unknown synthetic barcode')
    return {'received': True, 'application_key': registry[token]}

