# config.py
import os
from typing import Dict

class Config:
    """Configuration class for the BI Pipeline"""
    
    # OpenAI Configuration
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    
    # PostgreSQL Configuration (Business Data)
    POSTGRES_CONFIG = {
        "host": os.getenv("POSTGRES_HOST", "haier-db-clone.postgres.database.azure.com"),
        "port": int(os.getenv("POSTGRES_PORT", 5432)),
        "database": os.getenv("POSTGRES_DB", "haier_db"),
        "user": os.getenv("POSTGRES_USER", "katonic"),
        "password": os.getenv("POSTGRES_PASSWORD", "Password#12345")
    }
    
    # MongoDB Configuration (Users & Templates)
    MONGODB_CONFIG = {
        "uri": os.getenv("MONGO_URI", "mongodb+srv://cs-user:H7FkCNTtq2i9O7s3@meta-cluster.hdvnn.mongodb.net/?authSource=admin"),
        "db_name": os.getenv("MONGO_DB", "custom-app-db")
    }
    
    # Business Logic Configuration
    BUSINESS_RULES = {
        "exclude_zones": ["candy", "service", "casarte"],
        "default_limit": 25,
        "max_execution_time": 30.0,  # seconds
        "enable_caching": True
    }
    
    @classmethod
    def validate_config(cls) -> Dict[str, bool]:
        """Validate all required configuration"""
        validation = {
            "openai_api_key": bool(cls.OPENAI_API_KEY),
            "postgres_host": bool(cls.POSTGRES_CONFIG["host"]),
            "postgres_db": bool(cls.POSTGRES_CONFIG["database"]),
            "postgres_user": bool(cls.POSTGRES_CONFIG["user"]),
            "postgres_password": bool(cls.POSTGRES_CONFIG["password"]),
            "mongo_uri": bool(cls.MONGODB_CONFIG["uri"])
        }
        return validation
    
    @classmethod
    def get_pipeline_config(cls) -> Dict:
        """Get complete pipeline configuration"""
        return {
            "openai_api_key": cls.OPENAI_API_KEY,
            "postgres": cls.POSTGRES_CONFIG,
            "mongodb": cls.MONGODB_CONFIG,
            "business_rules": cls.BUSINESS_RULES
        }


