from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import PyMongoError
from app.config import settings


class Database:
    client: AsyncIOMotorClient | None = None


db = Database()


async def connect_to_mongo():
    """
    Connect to MongoDB and verify the connection with a ping.
    """
    try:
        db.client = AsyncIOMotorClient(
            settings.MONGODB_URI,
            serverSelectionTimeoutMS=5000,
        )

        # Actually verify that MongoDB is reachable
        await db.client.admin.command("ping")

        print("Connected to MongoDB successfully.")

        # Optional: verify the configured database
        database = db.client[settings.DATABASE_NAME]
        print(f"Using database: {database.name}")

    except PyMongoError as e:
        db.client = None
        print(f"MongoDB connection failed: {e}")
        raise


async def close_mongo_connection():
    """
    Close MongoDB connection when the application shuts down.
    """
    if db.client is not None:
        db.client.close()
        db.client = None
        print("MongoDB connection closed.")


def get_database():
    """
    Return the configured MongoDB database.
    """
    if db.client is None:
        raise RuntimeError("MongoDB client is not initialized.")

    return db.client[settings.DATABASE_NAME]