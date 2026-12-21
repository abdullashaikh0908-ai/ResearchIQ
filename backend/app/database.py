from pymongo import MongoClient
from .config import MONGODB_URI, MONGODB_DB
client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
db = client[MONGODB_DB]
papers = db["papers"]
users = db["users"]
def check_database():
    client.admin.command("ping")
    users.create_index("email", unique=True)
    papers.create_index([("owner_id", 1), ("uploaded_at", -1)])
