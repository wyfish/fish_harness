"""Caller regressions for the native final producer fixture implementation."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import test_business_final_replay_semantics as fixture


@pytest.mark.parametrize('caller_kind', ['inherited-or-valid-synthetic', 'valid-disjoint'])
def test_native_fixture_preserves_caller_context(tmp_path, caller_kind):
    original = os.environ.get(fixture.MARKER)
    if caller_kind == 'inherited-or-valid-synthetic' and original is not None:
        caller = original
    else:
        caller = json.dumps(dict(candidate_root=str((tmp_path / (caller_kind + '-candidate')).resolve()),
                                 state_dir=str((tmp_path / (caller_kind + '-state')).resolve())))
    context = json.loads(caller)
    assert set(context) == {'candidate_root', 'state_dir'}
    assert all(Path(value).is_absolute() and str(Path(value).resolve()) == value
               for value in context.values())
    with pytest.MonkeyPatch.context() as caller_patch:
        caller_patch.setenv(fixture.MARKER, caller)
        with pytest.MonkeyPatch.context() as fixture_patch:
            fixture.test_native_final_producer_allows_disjoint_full_fixture_and_rejects_same_context(
                tmp_path, fixture_patch)
        assert os.environ.get(fixture.MARKER) == caller
    assert os.environ.get(fixture.MARKER) == original
