import json
from pathlib import Path

def test_catalog_has_three_canonical_flows():
    root = Path(__file__).resolve().parents[3]
    data = json.loads((root/'workflows/catalog.json').read_text())
    ids = [f['id'] for f in data['flows']]
    assert ids == ['multi-agent-flow','security-incident-flow','finops-approval-flow']
    for f in data['flows']:
        assert 'workflowArtifacts' in f
        assert set(f['workflowArtifacts'].keys()) == {'azure','aws','gcp'}
