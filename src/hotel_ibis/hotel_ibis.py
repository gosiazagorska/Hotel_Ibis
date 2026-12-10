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
#                                  DATABASE INTERFACE
# =====================================================================================
class DatabaseModel(DeclarativeBase):
    # Wspólna klasa bazowa dla wszystkich tabel.
    pass


class RoomModel(DatabaseModel):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(10), unique=True)
    room_type: Mapped[str] = mapped_column(String(20))
    price_per_night: Mapped[float] = mapped_column(Float())

    @staticmethod
    def to_model(room: Room) -> RoomModel:
        # Zamienia zwykły obiekt Room na obiekt przeznaczony do zapisu w bazie.
        return RoomModel(
            number=room.number,
            room_type=room.room_type,
            price_per_night=room.price_per_night,
        )

    def from_model(self) -> Room:
        # Tworzy zwykły obiekt Room na podstawie rekordu z bazy.
        return Room(
            number=self.number,
            room_type=self.room_type,
            price_per_night=self.price_per_night,
        )


class UserModel(DatabaseModel):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # NOCASE wymusza unikalność nazwy bez rozróżniania wielkości liter w SQLite.
    name: Mapped[str] = mapped_column(String(50, collation="NOCASE"), unique=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    @staticmethod
    def to_model(user: User) -> UserModel:
        # Zamienia obiekt User na rekord użytkownika do zapisania w bazie.
        return UserModel(name=user.name, is_admin=user.is_admin)

    def from_model(self) -> User:
        # Tworzy obiekt User na podstawie rekordu użytkownika z bazy.
        return User(name=self.name, is_admin=self.is_admin)


class ReservationModel(DatabaseModel):
    __tablename__ = "reservations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), nullable=False)
    date_from: Mapped[date] = mapped_column(Date, nullable=False)
    date_to: Mapped[date] = mapped_column(Date, nullable=False)

    @staticmethod
    def to_model(
        reservation: Reservation, *, user_id: int, room_id: int
    ) -> ReservationModel:
        # Rezerwacja przechowuje nazwy, a tabela wymaga identyfikatorów kluczy obcych.
        return ReservationModel(
            id=reservation.id,
            user_id=user_id,
            room_id=room_id,
            date_from=reservation.date_from,
            date_to=reservation.date_to,
        )

    def from_model(self, *, user_name: str, room_number: str) -> Reservation:
        # Nazwy użytkownika i pokoju przekazuje wywołujący po odczytaniu kluczy obcych.
        return Reservation(
            id=self.id,
            user_name=user_name,
            room_number=room_number,
            date_from=self.date_from,
            date_to=self.date_to,
        )

# =====================================================================================
#                                       MAIN
# =====================================================================================
def main() -> None:
    print("Hotel Ibis")
    