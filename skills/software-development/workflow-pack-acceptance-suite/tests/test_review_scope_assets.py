"""Typed authorized external assets; fixture verdicts are not live signoff."""
import copy
import hashlib
import json
import pytest
from test_review_batch_aggregation import setup, gate, run, mutate, put, digest


def bind_assets(case, kinds=('external_doc', 'runtime', 'watchdog')):
    root, state, registry = case
    origin = root.parent / (root.name + '-origins')
    origin.mkdir(exist_ok=True)
    assets = []
    for kind in kinds:
        path = origin / (kind + '.txt')
        path.write_text('Authorized ' + kind + ' source\n')
        assets.append(dict(asset_id=kind, asset_type='external_source', origin_root='authorized', relative_path=path.name,
                           exists=True, content_sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    registry['scope_assets'] = assets
    registry['origin_roots'] = {'authorized': str(origin)}
    tokens = ['asset:' + a['asset_id'] for a in assets]
    registry['covered_files'].extend(tokens)
    registry['boundaries'][0]['covered_files'].extend(tokens)
    refresh(case)
    return origin


def refresh(case):
    root, state, registry = case
    mutate(state, 'plan.json', lambda d: d.update(review_boundaries=registry))
    mutate(state, 'authority/boundaries.json', lambda d: d.update(review_registry_sha256=digest(registry), authorized_origin_roots=registry.get('origin_roots', {})))
    mutate(state, 'verification.json', lambda d: d.update(review_registry_sha256=digest(registry)))
    for p in (state / 'reviews').glob('*.json'):
        d = json.loads(p.read_text())
        boundary = next(b for b in registry['boundaries'] if b['boundary_id'] == d['boundary_id'])
        d.update(covered_files=boundary['covered_files'], review_registry_sha256=digest(registry))
        put(state, str(p.relative_to(state)), d)


def test_external_doc_runtime_watchdog_positive(setup):
    root, state, _ = setup
    original = gate.compute_candidate_fingerprint(root, state)
    bind_assets(setup)
    assert gate.compute_candidate_fingerprint(root, state) == original
    assert run(setup)['valid'], run(setup)['errors']


@pytest.mark.parametrize('kind', ['external_doc', 'runtime', 'watchdog'])
def test_external_mutation_stales_without_changing_pack_hash(setup, kind):
    root, state, _ = setup
    origin = bind_assets(setup)
    original = gate.compute_candidate_fingerprint(root, state)
    (origin / (kind + '.txt')).write_text('Tampered source\n')
    assert gate.compute_candidate_fingerprint(root, state) == original
    result = run(setup)
    assert not result['valid']
    assert any('STALE' in e for e in result['errors'])


@pytest.mark.parametrize('change', ['absolute', 'traversal', 'unknownroot', 'nohash', 'fake_missing', 'wronghash', 'symlink', 'parent_symlink', 'root_symlink', 'unauthorizedroot', 'unknownasset', 'uncoveredasset', 'duplicate', 'budget', 'unknown_type', 'raw_git'])
def test_scope_assets_fail_closed(setup, change):
    origin = bind_assets(setup)
    root, state, registry = setup
    asset = registry['scope_assets'][0]
    if change == 'absolute': asset['relative_path'] = str(origin / 'external_doc.txt')
    elif change == 'traversal': asset['relative_path'] = '../external_doc.txt'
    elif change == 'unknownroot': asset['origin_root'] = 'unknown'
    elif change == 'nohash': asset.pop('content_sha256')
    elif change == 'fake_missing': asset['exists'] = False
    elif change == 'wronghash': asset['content_sha256'] = '0' * 64
    elif change == 'symlink':
        p = origin / 'external_doc.txt'; p.unlink(); p.symlink_to(origin / 'runtime.txt')
    elif change == 'parent_symlink':
        (origin / 'alias').symlink_to(origin, target_is_directory=True); asset['relative_path'] = 'alias/external_doc.txt'
    elif change == 'root_symlink':
        alias = origin.parent / (origin.name + '-alias'); alias.symlink_to(origin, target_is_directory=True)
        registry['origin_roots']['authorized'] = str(alias)
    elif change == 'unknownasset': registry['boundaries'][0]['covered_files'].append('asset:unknown'); registry['covered_files'].append('asset:unknown')
    elif change == 'uncoveredasset': registry['covered_files'].remove('asset:external_doc'); registry['boundaries'][0]['covered_files'].remove('asset:external_doc')
    elif change == 'duplicate': registry['scope_assets'].append(copy.deepcopy(asset))
    elif change == 'budget':
        registry['boundaries'][0]['covered_files'].extend(['two.py', 'extra.py']); registry['covered_files'].append('extra.py'); (root / 'extra.py').write_text('extra')
    elif change == 'unknown_type': asset['asset_type'] = 'arbitrary'
    elif change == 'raw_git':
        (root / '.git').mkdir(); (root / '.git/hook').write_text('hook')
        registry['covered_files'].append('.git/hook'); registry['boundaries'][0]['covered_files'].append('.git/hook')
    refresh(setup)
    if change == 'unauthorizedroot': mutate(state, 'authority/boundaries.json', lambda d: d.update(authorized_origin_roots={}))
    assert not run(setup)['valid'], change


def test_installed_hook_is_explicit_deployment_support(setup):
    bind_assets(setup, ('hook',))
    setup[2]['scope_assets'][0]['asset_type'] = 'deployment_support'
    refresh(setup)
    assert run(setup)['valid'], run(setup)['errors']


@pytest.mark.parametrize('path', ['__pycache__/source.py', '.pytest_cache/source.py', '.hermes/archive/source.py'])
def test_fingerprint_excluded_raw_candidate_source_rejected(setup, path):
    root, state, registry = setup
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('Excluded candidate bytes')
    registry['covered_files'].append(path)
    registry['boundaries'][0]['covered_files'].append(path)
    refresh(setup)
    assert not run(setup)['valid']


def test_symlink_loop_fails_without_exception(setup):
    origin = bind_assets(setup)
    target = origin / 'external_doc.txt'
    target.unlink()
    target.symlink_to(target)
    assert not run(setup)['valid']


def test_disappearance_is_stale(setup):
    origin = bind_assets(setup)
    (origin / 'runtime.txt').unlink()
    result = run(setup)
    assert not result['valid']
    assert any('STALE' in e for e in result['errors'])
