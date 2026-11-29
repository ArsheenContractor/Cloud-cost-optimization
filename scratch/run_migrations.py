import os
import sys
import subprocess

# Ensure we have the backend directory in the path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
os.chdir(backend_dir)
sys.path.append(backend_dir)

# Load env variables
from dotenv import load_dotenv
load_dotenv()

def run_cmd(args):
    print(f"Running command: {' '.join(args)}")
    result = subprocess.run(args, capture_output=True, text=True, shell=True)
    print(f"Return code: {result.returncode}")
    print("STDOUT:")
    print(result.stdout)
    print("STDERR:")
    print(result.stderr)
    return result.returncode

if __name__ == "__main__":
    # Get python executable
    python_exe = sys.executable
    print(f"Using Python: {python_exe}")
    
    # 1. Run alembic current
    run_cmd([python_exe, "-m", "alembic", "current"])
    
    # 2. Run alembic revision --autogenerate
    run_cmd([python_exe, "-m", "alembic", "revision", "--autogenerate", "-m", "create_explanation_snapshots"])
    
    # 3. Run alembic upgrade head
    run_cmd([python_exe, "-m", "alembic", "upgrade", "head"])
