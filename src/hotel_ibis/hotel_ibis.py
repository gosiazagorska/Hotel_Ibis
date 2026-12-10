# =====================================================================================
#                                    INCLUDES
# =====================================================================================
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from math import isfinite
from pathlib import Path

from sqlalchemy import Boolean, Date, Float, ForeignKey, String, create_engine, select
from sqlalchemy.engine import Engine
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


def normalize_name(name: str) -> str:
    # Usuwa skrajne spacje i ujednolica wielkość liter przy porównywaniu nazw.
    if not isinstance(name, str):
        raise TypeError("User name must be a string.")
    return name.strip().casefold()


def validate_room(room: Room) -> None:
    # Numer pokoju składa się z cyfr i mieści się w limicie kolumny bazy danych.
    if (
        not isinstance(room.number, str)
        or not room.number.isdigit()
        or len(room.number) > 10
    ):
        raise ValueError("Room number must contain 1 to 10 digits.")

    # Typ musi być jednym z typów obsługiwanych przez gramatykę projektu.
    if not isinstance(room.room_type, str) or room.room_type not in {
        "single",
        "double",
        "family",
    }:
        raise ValueError("Room type must be single, double, or family.")

    # Cena musi być skończoną liczbą nieujemną; bool nie jest poprawną ceną.
    price = room.price_per_night
    if (
        isinstance(price, bool)
        or not isinstance(price, (int, float))
        or not isfinite(price)
        or price < 0
    ):
        raise ValueError("Price per night must be a finite, non-negative number.")


def validate_user(user: User) -> None:
    # Nazwa nie może być pusta ani zawierać spacji, bo gramatyka przyjmuje jedno słowo.
    name = normalize_name(user.name)
    if not name:
        raise ValueError("User name cannot be empty.")
    if any(character.isspace() for character in name):
        raise ValueError("User name must be a single word.")

    # Flaga uprawnień użytkownika może mieć wyłącznie wartość logiczną.
    if not isinstance(user.is_admin, bool):
        raise TypeError("Administrator flag must be a boolean value.")


def validate_dates(date_from: date, date_to: date) -> None:
    # Odrzuca wartości datetime, bo dalsze porównania dotyczą samych dat.
    if (
        not isinstance(date_from, date)
        or isinstance(date_from, datetime)
        or not isinstance(date_to, date)
        or isinstance(date_to, datetime)
    ):
        raise TypeError("Reservation dates must be valid dates.")

    # Wyjazd musi nastąpić po przyjeździe, a przyjazd nie może być w przeszłości.
    if date_to <= date_from:
        raise ValueError("End date must be later than start date.")
    if date_from < date.today():
        raise ValueError("Reservations cannot start in the past.")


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


def prepare_db() -> Engine:
    # Tworzy folder na plik bazy, jeśli nie istnieje.
    DEFAULT_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Otwiera połączenie z bazą SQLite wskazaną w stałej projektu.
    engine = create_engine(f"sqlite:///{DEFAULT_DATABASE_PATH.as_posix()}")

    # Tworzy wszystkie tabele zadeklarowane przez modele, jeśli ich jeszcze nie ma.
    DatabaseModel.metadata.create_all(engine)

    # Dane przykładowe dodaje tylko wtedy, gdy wszystkie tabele są puste.
    with Session(engine) as session:
        database_is_empty = (
            session.scalar(select(RoomModel.id).limit(1)) is None
            and session.scalar(select(UserModel.id).limit(1)) is None
            and session.scalar(select(ReservationModel.id).limit(1)) is None
        )
        if database_is_empty:
            session.add_all(
                [RoomModel.to_model(room) for room in example_rooms]
                + [UserModel.to_model(user) for user in example_users]
            )
            session.commit()

    return engine


# =====================================================================================
#                                       MAIN
# =====================================================================================
def main() -> None:
    # Przy każdym starcie otwiera tę samą bazę, zamiast tworzyć nową w pamięci.
    engine = prepare_db()
    try:
        print("Hotel Ibis")
    finally:
        # Zamyka połączenia, ale nie usuwa pliku ani zapisanych w nim danych.
        engine.dispose()
    