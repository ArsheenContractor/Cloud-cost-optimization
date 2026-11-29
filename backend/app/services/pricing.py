from typing import Optional

# EC2 Hourly Pricing mapping
INSTANCE_PRICING = {
    "t3.nano": 0.0052,
    "t3.micro": 0.0104,
    "t3.small": 0.0208,
    "t3.medium": 0.0416,
    "t3.large": 0.0832,
    "t2.nano": 0.0058,
    "t2.micro": 0.0116,
    "t2.small": 0.0230,
    "m5.large": 0.0960,
    "c6g.xlarge": 0.1360,
    "r5.2xlarge": 0.5040
}
DEFAULT_HOURLY_RATE = 0.0500

# S3 Pricing rates per GB-month
S3_STANDARD_GB_RATE = 0.023
S3_STANDARD_IA_GB_RATE = 0.0125
S3_GLACIER_GB_RATE = 0.0036

# Lambda Pricing rates
LAMBDA_INVOCATION_RATE_PER_MILLION = 0.20
LAMBDA_GB_SECOND_RATE = 0.0000166667

def get_ec2_hourly_rate(instance_type: str) -> float:
    """Returns the hourly run rate of an EC2 instance type."""
    return INSTANCE_PRICING.get(instance_type.lower(), DEFAULT_HOURLY_RATE)

def get_ec2_monthly_cost(instance_type: str) -> float:
    """Returns the monthly cost of an EC2 instance type based on a 730-hour month."""
    return get_ec2_hourly_rate(instance_type) * 730

def get_s3_monthly_cost(bucket_size_bytes: float) -> float:
    """Returns the monthly standard storage cost of an S3 bucket based on size."""
    size_gb = bucket_size_bytes / (1024.0 ** 3)
    return size_gb * S3_STANDARD_GB_RATE

def get_s3_glacier_monthly_cost(bucket_size_bytes: float) -> float:
    """Returns the monthly Glacier storage cost of an S3 bucket based on size."""
    size_gb = bucket_size_bytes / (1024.0 ** 3)
    return size_gb * S3_GLACIER_GB_RATE

def get_s3_ia_monthly_cost(bucket_size_bytes: float) -> float:
    """Returns the monthly Infrequent Access storage cost of an S3 bucket based on size."""
    size_gb = bucket_size_bytes / (1024.0 ** 3)
    return size_gb * S3_STANDARD_IA_GB_RATE

def get_lambda_monthly_cost(memory_mb: int, monthly_invocations: float, avg_duration_ms: float = 100.0) -> float:
    """
    Returns the monthly baseline running cost of a Lambda function
    based on its memory configuration and execution frequency.
    """
    # 1. Invocation charge
    inv_charge = (monthly_invocations / 1_000_000.0) * LAMBDA_INVOCATION_RATE_PER_MILLION
    # 2. Duration charge: GB-seconds * rate
    duration_seconds = monthly_invocations * (avg_duration_ms / 1000.0)
    memory_gb = memory_mb / 1024.0
    gb_seconds = duration_seconds * memory_gb
    duration_charge = gb_seconds * LAMBDA_GB_SECOND_RATE
    return inv_charge + duration_charge
