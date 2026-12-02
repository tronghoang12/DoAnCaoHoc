"""
Module database.py: Khởi tạo và quản lý CSDL SQLAlchemy cho SSA.
Hỗ trợ cả SQLite cục bộ lẫn PostgreSQL/MySQL.
"""

from datetime import datetime
from sqlalchemy import create_engine, Column, String, Integer, Float, DateTime, Date, ForeignKey, Index
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()

class Customer(Base):
    __tablename__ = "customers"
    customer_id = Column(String(50), primary_key=True)
    full_name = Column(String(100))
    phone = Column(String(20))
    membership_tier = Column(String(20), default="Standard")
    created_at = Column(DateTime, default=datetime.utcnow)

class Staff(Base):
    __tablename__ = "staff"
    staff_id = Column(String(50), primary_key=True)
    full_name = Column(String(100), nullable=False)
    role = Column(String(50), default="Technician")
    status = Column(String(20), default="Active")

class Service(Base):
    __tablename__ = "services"
    service_id = Column(String(50), primary_key=True)
    service_name = Column(String(150), nullable=False)
    category = Column(String(50))
    default_price = Column(Float, nullable=False)
    duration_mins = Column(Integer, default=45)

class Product(Base):
    __tablename__ = "products"
    product_id = Column(String(50), primary_key=True)
    product_name = Column(String(150), nullable=False)
    category = Column(String(50))
    unit_price = Column(Float, nullable=False)
    cost_of_goods = Column(Float, nullable=False)
    stock_quantity = Column(Integer, default=0)

class ServiceLog(Base):
    __tablename__ = "service_logs"
    log_id = Column(Integer, primary_key=True, autoincrement=True)
    transaction_id = Column(String(50), nullable=False, index=True)
    date_time = Column(DateTime, nullable=False, index=True)
    customer_id = Column(String(50), index=True)
    service_id = Column(String(50))
    service_name = Column(String(150), nullable=False)
    service_price = Column(Float, nullable=False)
    staff_id = Column(String(50))

class ProductSale(Base):
    __tablename__ = "product_sales"
    sale_id = Column(String(50), primary_key=True)
    transaction_id = Column(String(50), nullable=False, index=True)
    date_time = Column(DateTime, nullable=False, index=True)
    customer_id = Column(String(50), index=True)
    product_id = Column(String(50))
    product_name = Column(String(150), nullable=False)
    quantity = Column(Integer, default=1)
    unit_price = Column(Float, nullable=False)
    cost_of_goods = Column(Float, nullable=False)

class DailyRevenue(Base):
    __tablename__ = "daily_revenue"
    report_date = Column(Date, primary_key=True)
    service_revenue = Column(Float, default=0.0)
    product_revenue = Column(Float, default=0.0)
    total_revenue = Column(Float, default=0.0)
    discount_amount = Column(Float, default=0.0)
    cost_amount = Column(Float, default=0.0)
    net_profit = Column(Float, default=0.0)

def init_database(db_url="sqlite:///smart_store.db"):
    """Tạo bảng và trả về session factory."""
    engine = create_engine(db_url, echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    return engine, Session

if __name__ == "__main__":
    engine, Session = init_database()
    print("Khởi tạo CSDL SQLite thành công: smart_store.db")