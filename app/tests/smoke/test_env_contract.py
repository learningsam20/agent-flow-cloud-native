from pathlib import Path

def test_env_example_has_provider_namespaces():
    text = (Path(__file__).resolve().parents[3]/'.env.example').read_text()
    for key in ['CLOUD_PROVIDER','AZURE_FOUNDRY_PROJECT_ENDPOINT','AWS_BEDROCK_MODEL_ID','GCP_VERTEX_MODEL']:
        assert key in text
