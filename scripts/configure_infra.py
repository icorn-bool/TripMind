"""Wire the two reference apps to the optional local Docker data services."""
from pathlib import Path
from urllib.parse import quote
from dotenv import dotenv_values, set_key

root = Path(__file__).resolve().parents[1]
values = dotenv_values(root / "runtime/infra.env")
travel = root / "repos/Travel-Agent/backend/.env"
for key, value in {
    "POSTGRES_HOST": "127.0.0.1", "POSTGRES_PORT": "15432",
    "POSTGRES_USER": values["POSTGRES_USER"], "POSTGRES_PASSWORD": values["POSTGRES_PASSWORD"],
    "POSTGRES_DB": "travel_agent", "REDIS_HOST": "127.0.0.1", "REDIS_PORT": "16379",
    "REDIS_PASSWORD": values["REDIS_PASSWORD"],
}.items():
    set_key(str(travel), key, value)
url = f"postgresql://{quote(values['POSTGRES_USER'], safe='')}:{quote(values['POSTGRES_PASSWORD'], safe='')}@127.0.0.1:15432/tripbreeze"
set_key(str(root / "repos/tripbreeze-ai/.env"), "DATABASE_URL", url)
print("Reference app database configuration updated. No API credentials changed.")
