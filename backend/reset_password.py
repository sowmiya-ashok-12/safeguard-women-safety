import asyncio

from app.database import connect_to_mongo, get_database
from app.services.auth_service import get_password_hash


EMAIL = "sowmiashok2005@gmail.com"
NEW_PASSWORD = "Sowmiya@123"


async def main():
    await connect_to_mongo()

    db = get_database()

    user = await db.users.find_one({"email": EMAIL})

    if not user:
        print("USER NOT FOUND")
        return

    new_hash = get_password_hash(NEW_PASSWORD)

    result = await db.users.update_one(
        {"email": EMAIL},
        {
            "$set": {
                "password_hash": new_hash
            }
        }
    )

    if result.modified_count == 1:
        print("\nPASSWORD RESET SUCCESSFULLY")
        print("Email:", EMAIL)
        print("New password: Sowmiya@123")
    else:
        print("\nPASSWORD WAS NOT UPDATED")


asyncio.run(main())