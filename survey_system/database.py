from motor.motor_asyncio import AsyncIOMotorClient
from config import settings

class Database:
    client: AsyncIOMotorClient = None
    db = None

    async def connect_to_database(self):
        """连接数据库"""
        self.client = AsyncIOMotorClient(settings.MONGODB_URL)
        self.db = self.client[settings.DATABASE_NAME]
        
        # 创建索引
        await self.db.users.create_index("username", unique=True)
        await self.db.surveys.create_index("survey_id", unique=True)
        await self.db.surveys.create_index("user_id")
        await self.db.questions.create_index("survey_id")
        await self.db.responses.create_index("survey_id")
        
    async def close_database_connection(self):
        """关闭数据库连接"""
        if self.client:
            self.client.close()

database = Database()

# 依赖注入函数
async def get_db():
    return database.db