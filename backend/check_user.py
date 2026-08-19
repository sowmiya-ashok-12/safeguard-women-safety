import asyncio
from app.database import connect_to_mongo, get_database


async def main():
    await connect_to_mongo()

    db = get_database()

    user = await db.users.find_one(
        {"email": "sowmiashok2005@gmail.com"}
    )

    if user:
        print("\nUSER FOUND")
        print("ID:", user.get("_id"))
        print("Name:", user.get("name"))
        print("Email:", user.get("email"))
        print("Password hash exists:", bool(user.get("password_hash")))
    else:
        print("\nUSER NOT FOUND")


asyncio.run(main())