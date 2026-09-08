import logging
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import PyMongoError
from app.config import settings

logger = logging.getLogger(__name__)


class Database:
    client: AsyncIOMotorClient | None = None


db = Database()


async def init_indexes():
    """
    Ensure essential MongoDB indexes exist for performance and security.
    """
    if db.client is None:
        return
    try:
        database = db.client[settings.DATABASE_NAME]

        # Users: Unique email index
        await database.users.create_index("email", unique=True)

        # Emergency Contacts: Fast lookup by user_id
        await database.emergency_contacts.create_index("user_id")

        # Emergency Events: Indexes for fast status checks and token lookups
        await database.emergency_events.create_index("id", unique=True)
        await database.emergency_events.create_index("user_id")
        await database.emergency_events.create_index("tracking_token")
        await database.emergency_events.create_index("video_token_hash")

        # SOS Locations: History queries
        await database.sos_locations.create_index([("event_id", 1), ("timestamp", 1)])

        # Evidence: Token lookups and event-based queries
        await database.sos_evidence.create_index("event_id")
        await database.sos_evidence.create_index("secure_token_hash")

        # Notification logs: Audit queries
        await database.notification_logs.create_index("event_id")
        logger.info("MongoDB indexes verified successfully.")
    except Exception as e:
        logger.warning(f"Could not initialize database indexes: {e}")


async def connect_to_mongo():
    """
    Connect to MongoDB and verify the connection with a ping.
    """
    try:
        db.client = AsyncIOMotorClient(
            settings.MONGODB_URI,
            serverSelectionTimeoutMS=5000,
            maxPoolSize=settings.DATABASE_MAX_POOL_SIZE,
            minPoolSize=settings.DATABASE_MIN_POOL_SIZE,
        )

        # Actually verify that MongoDB is reachable
        await db.client.admin.command("ping")

        logger.info("Connected to MongoDB successfully.")

        database = db.client[settings.DATABASE_NAME]
        logger.info(f"Using database: {database.name}")

        await init_indexes()

    except PyMongoError as e:
        db.client = None
        logger.error(f"MongoDB connection failed: {e}")
        raise


async def close_mongo_connection():
    """
    Close MongoDB connection when the application shuts down.
    """
    if db.client is not None:
        db.client.close()
        db.client = None
        logger.info("MongoDB connection closed.")


def get_database():
    """
    Return the configured MongoDB database.
    """
    if db.client is None:
        raise RuntimeError("MongoDB client is not initialized.")

    return db.client[settings.DATABASE_NAME]