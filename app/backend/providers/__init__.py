from config import settings


def get_provider():
    provider = settings.provider
    if provider == "azure":
        from .azure_adapter import AzureProviderAdapter
        return AzureProviderAdapter()
    if provider == "aws":
        from .aws_adapter import AwsProviderAdapter
        return AwsProviderAdapter()
    if provider == "gcp":
        from .gcp_adapter import GcpProviderAdapter
        return GcpProviderAdapter()
    raise ValueError(f"Unsupported CLOUD_PROVIDER={provider}")
