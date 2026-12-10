# =====================================================================================
#                                    INCLUDES
# =====================================================================================
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import Boolean, Date, Float, ForeignKey, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

# Baza danych leży w lokalnym pliku SQLite.
DEFAULT_DATABASE_PATH = Path("local/hotel_ibis.db")


# =====================================================================================
#                                    DATA MODEL
# =====================================================================================
@dataclass
class Room:
    number: str
    room_type: str
    price_per_night: float


@dataclass
class User:
    name: str
    is_admin: bool = False


@dataclass
class Reservation:
    id: int
    user_name: str
    room_number: str
    date_from: date
    date_to: date


# Początkowa lista pokoi 
example_rooms: list[Room] = [
    Room(number="101", room_type="single", price_per_night=199.99),
    Room(number="102", room_type="single", price_per_night=199.99),
    Room(number="201", room_type="double", price_per_night=299.99),
    Room(number="202", room_type="double", price_per_night=299.99),
    Room(number="301", room_type="family", price_per_night=449.99),
]

# Początkowi użytkownicy 
example_users: list[User] = [
    User(name="admin", is_admin=True),
    User(name="anna"),
]


# =====================================================================================
#                                       MAIN
# =====================================================================================
def main() -> None:
    print("Hotel Ibis")