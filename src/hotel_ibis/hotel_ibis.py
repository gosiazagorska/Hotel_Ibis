"""Hotel reservation chatbot and its SQLite-backed operations."""

# =====================================================================================
#                                    INCLUDES
# =====================================================================================
from __future__ import annotations

import importlib
import importlib.util
from dataclasses import dataclass, field
from datetime import date
from math import isfinite
from pathlib import Path
from types import ModuleType

from lark import Lark, Token, Transformer
from lark.exceptions import LarkError
from sqlalchemy import Boolean, Date, Float, ForeignKey, String, create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

readline: ModuleType | None = None
if importlib.util.find_spec("readline") is not None:
    readline = importlib.import_module("readline")
if readline is not None:
    readline.set_auto_history(True)

# Baza danych leży w lokalnym pliku SQLite.
DEFAULT_DATABASE_PATH = Path("local/hotel_ibis.db")

# Gramatyka zapytań leży w pliku obok kodu.
GRAMMAR_PATH = Path(__file__).parent / "static" / "grammar.txt"


# =====================================================================================
#                                    DATA MODEL
# =====================================================================================
@dataclass
class Room:
    """A hotel room and its nightly price."""

    number: str
    room_type: str
    price_per_night: float


@dataclass
class User:
    """An application account and its access role."""

    name: str
    is_admin: bool = False


@dataclass
class Reservation:
    """A room reservation over a date range."""

    id: int
    user_name: str
    room_number: str
    date_from: date
    date_to: date


def normalize_name(name: str) -> str:
    """Normalize a user name for case-insensitive lookup."""
    # Usuwa skrajne spacje i ujednolica wielkość liter przy porównywaniu nazw.
    return name.strip().casefold()


def validate_room(room: Room) -> None:
    """Validate a room's number, type, and nightly price."""
    # Numer pokoju składa się z cyfr i mieści się w limicie kolumny bazy danych.
    if not room.number.isdigit() or len(room.number) > 10:
        raise ValueError("Room number must contain 1 to 10 digits.")

    # Typ musi być jednym z typów obsługiwanych przez gramatykę projektu.
    if room.room_type not in {"single", "double", "family"}:
        raise ValueError("Room type must be single, double, or family.")

    # Cena musi być skończoną liczbą nieujemną.
    if not isfinite(room.price_per_night) or room.price_per_night < 0:
        raise ValueError("Price per night must be a finite, non-negative number.")


def validate_user(user: User) -> None:
    """Validate that a user has a non-empty, single-word name."""
    # Nazwa nie może być pusta ani zawierać spacji, bo gramatyka przyjmuje jedno słowo.
    name = normalize_name(user.name)
    if not name:
        raise ValueError("User name cannot be empty.")
    if any(character.isspace() for character in name):
        raise ValueError("User name must be a single word.")


def validate_dates(date_from: date, date_to: date) -> None:
    """Reject invalid or past reservation date ranges."""
    # Wyjazd musi nastąpić po przyjeździe, a przyjazd nie może być w przeszłości.
    if date_to <= date_from:
        raise ValueError("End date must be later than start date.")
    if date_from < date.today():
        raise ValueError("Reservations cannot start in the past.")


# Dane startowe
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
class DatabaseModel(DeclarativeBase):  # pylint: disable=too-few-public-methods
    """Base class for SQLAlchemy table mappings."""


class RoomModel(DatabaseModel):  # pylint: disable=too-many-ancestors
    """Persisted representation of a hotel room."""

    __tablename__ = "rooms"

    # `id` jest kluczem wewnętrznym, a numer pokoju musi być unikalny.
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(10), unique=True)
    room_type: Mapped[str] = mapped_column(String(20))
    price_per_night: Mapped[float] = mapped_column(Float())

    @staticmethod
    def to_model(room: Room) -> RoomModel:
        """Convert a domain room to its database representation."""
        # Zamienia zwykły obiekt Room na obiekt przeznaczony do zapisu w bazie.
        return RoomModel(
            number=room.number,
            room_type=room.room_type,
            price_per_night=room.price_per_night,
        )

    def from_model(self) -> Room:
        """Convert this database row to a domain room."""
        # Tworzy zwykły obiekt Room na podstawie rekordu z bazy.
        return Room(
            number=self.number,
            room_type=self.room_type,
            price_per_night=self.price_per_night,
        )


class UserModel(DatabaseModel):  # pylint: disable=too-many-ancestors
    """Persisted representation of an application user."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # NOCASE wymusza unikalność nazwy bez rozróżniania wielkości liter w SQLite.
    name: Mapped[str] = mapped_column(String(50, collation="NOCASE"), unique=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    @staticmethod
    def to_model(user: User) -> UserModel:
        """Convert a domain user to its database representation."""
        # Zamienia obiekt User na rekord użytkownika do zapisania w bazie.
        return UserModel(name=user.name, is_admin=user.is_admin)

    def from_model(self) -> User:
        """Convert this database row to a domain user."""
        # Tworzy obiekt User na podstawie rekordu użytkownika z bazy.
        return User(name=self.name, is_admin=self.is_admin)


class ReservationModel(DatabaseModel):  # pylint: disable=too-many-ancestors
    """Persisted representation of a room reservation."""

    # Reprezentuje rezerwację w bazie; użytkownika i pokój wskazują klucze obce.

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
        """Convert a reservation and its foreign keys to a database row."""
        # Rezerwacja przechowuje nazwy, a tabela wymaga identyfikatorów kluczy obcych.
        return ReservationModel(
            id=reservation.id,
            user_id=user_id,
            room_id=room_id,
            date_from=reservation.date_from,
            date_to=reservation.date_to,
        )

    def from_model(self, *, user_name: str, room_number: str) -> Reservation:
        """Convert this database row to a reservation with display names."""
        # Nazwy użytkownika i pokoju przekazuje wywołujący po odczytaniu kluczy obcych.
        return Reservation(
            id=self.id,
            user_name=user_name,
            room_number=room_number,
            date_from=self.date_from,
            date_to=self.date_to,
        )


def prepare_db() -> Engine:
    """Create the SQLite database and seed it when it is empty."""
    # Otwiera bazę, tworzy brakujące tabele i inicjuje puste dane startowe.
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
#                                  ROOM OPERATIONS
# =====================================================================================
def add_room(engine: Engine, room: Room) -> None:
    """Validate and insert a room, raising ValueError for invalid data."""
    # Waliduje i zapisuje pokój; zgłasza błąd, gdy numer jest już zajęty.
    # Sprawdza dane przed zapisem, żeby błędne wartości nie trafiły do bazy.
    validate_room(room)
    with Session(engine) as session:
        existing = session.scalar(
            select(RoomModel.id).where(RoomModel.number == room.number)
        )
        if existing is not None:
            raise ValueError(f"Room {room.number} already exists.")
        session.add(RoomModel.to_model(room))
        session.commit()


def retrieve_room_by_number(engine: Engine, number: str) -> Room | None:
    """Return a room by number, or None if it does not exist."""
    # Zwraca pokój o podanym numerze albo None, gdy takiego pokoju nie ma.
    with Session(engine) as session:
        room = session.scalar(select(RoomModel).where(RoomModel.number == number))
        return room.from_model() if room is not None else None


def list_rooms(engine: Engine) -> list[Room]:
    """Return all rooms ordered by room number."""
    # Pobiera wszystkie pokoje jako obiekty logiki aplikacji.
    # Zwraca wszystkie pokoje posortowane po numerze.
    with Session(engine) as session:
        rooms = session.scalars(select(RoomModel).order_by(RoomModel.number)).all()
        return [room.from_model() for room in rooms]


def delete_room_by_number(engine: Engine, number: str) -> bool:
    """Delete an unreserved room and report whether it existed."""
    # Usuwa pokój, jeśli istnieje i nie ma do niego przypisanych rezerwacji.
    # Usuwa pokój i zwraca True; gdy pokoju nie ma, zwraca False.
    with Session(engine) as session:
        room = session.scalar(select(RoomModel).where(RoomModel.number == number))
        if room is None:
            return False
        has_reservations = session.scalar(
            select(ReservationModel.id)
            .where(ReservationModel.room_id == room.id)
            .limit(1)
        )
        if has_reservations is not None:
            raise ValueError(f"Room {number} has reservations and cannot be removed.")
        session.delete(room)
        session.commit()
        return True


# =====================================================================================
#                                  USER OPERATIONS
# =====================================================================================
def add_user(engine: Engine, user: User) -> None:
    """Validate and insert a user with a unique normalized name."""
    # Waliduje i dodaje konto; nazwy kont są unikalne bez względu na wielkość liter.
    # Sprawdza dane przed zapisem, żeby błędne wartości nie trafiły do bazy.
    validate_user(user)
    name = " ".join(user.name.split())
    with Session(engine) as session:
        # Kolumna name ma collation NOCASE, więc porównanie ignoruje wielkość liter.
        existing = session.scalar(select(UserModel.id).where(UserModel.name == name))
        if existing is not None:
            raise ValueError(f"User {name} already exists.")
        session.add(UserModel.to_model(User(name=name, is_admin=user.is_admin)))
        session.commit()


def retrieve_user_by_name(engine: Engine, name: str) -> User | None:
    """Return a user by case-insensitive name, or None if absent."""
    # Zwraca użytkownika o podanej nazwie albo None, gdy takiego nie ma.
    with Session(engine) as session:
        user = session.scalar(
            select(UserModel).where(UserModel.name == normalize_name(name))
        )
        return user.from_model() if user is not None else None


def list_users(engine: Engine) -> list[User]:
    """Return all users ordered by name."""
    # Pobiera wszystkie konta posortowane po nazwie.
    # Zwraca wszystkich użytkowników posortowanych po nazwie.
    with Session(engine) as session:
        users = session.scalars(select(UserModel).order_by(UserModel.name)).all()
        return [user.from_model() for user in users]


def delete_user_by_name(engine: Engine, name: str) -> bool:
    """Delete a user without reservations and report whether it existed."""
    # Usuwa konto, jeśli istnieje i nie ma przypisanych do niego rezerwacji.
    # Usuwa użytkownika i zwraca True; gdy go nie ma, zwraca False.
    with Session(engine) as session:
        user = session.scalar(
            select(UserModel).where(UserModel.name == normalize_name(name))
        )
        if user is None:
            return False
        has_reservations = session.scalar(
            select(ReservationModel.id)
            .where(ReservationModel.user_id == user.id)
            .limit(1)
        )
        if has_reservations is not None:
            raise ValueError(
                f"User {user.name} has reservations and cannot be removed."
            )
        session.delete(user)
        session.commit()
        return True


# =====================================================================================
#                                RESERVATION OPERATIONS
# =====================================================================================
def _room_is_free(
    session: Session, room_id: int, date_from: date, date_to: date
) -> bool:
    """Check whether a room has no reservation overlapping the date range."""
    # Sprawdza kolizję terminów; dzień wyjazdu nie należy do pobytu.
    # Dwa przedziały [od, do) nakładają się, gdy nowy_od < stary_do i nowy_do > stary_od.
    collision = session.scalar(
        select(ReservationModel.id)
        .where(
            ReservationModel.room_id == room_id,
            ReservationModel.date_from < date_to,
            ReservationModel.date_to > date_from,
        )
        .limit(1)
    )
    return collision is None


def is_room_available(
    engine: Engine, room_number: str, date_from: date, date_to: date
) -> bool:
    """Check whether an existing room is available for the given dates."""
    # Sprawdza, czy pokój istnieje i jest wolny w podanym terminie.
    validate_dates(date_from, date_to)
    with Session(engine) as session:
        room = session.scalar(select(RoomModel).where(RoomModel.number == room_number))
        if room is None:
            raise ValueError(f"Room {room_number} does not exist.")
        return _room_is_free(session, room.id, date_from, date_to)


def list_available_rooms(engine: Engine, date_from: date, date_to: date) -> list[Room]:
    """Return rooms available for the given date range."""
    # Zwraca wszystkie pokoje wolne w podanym terminie.
    validate_dates(date_from, date_to)
    with Session(engine) as session:
        rooms = session.scalars(select(RoomModel).order_by(RoomModel.number)).all()
        return [
            room.from_model()
            for room in rooms
            if _room_is_free(session, room.id, date_from, date_to)
        ]


def add_reservation(
    engine: Engine,
    user_name: str,
    room_number: str,
    date_from: date,
    date_to: date,
) -> Reservation:
    """Validate and create a reservation for an available room."""
    # Sprawdza dane i dostępność pokoju, a następnie zapisuje rezerwację.
    # Waliduje daty, sprawdza użytkownika, pokój i kolizję, a potem zapisuje rezerwację.
    validate_dates(date_from, date_to)
    with Session(engine) as session:
        user = session.scalar(
            select(UserModel).where(UserModel.name == normalize_name(user_name))
        )
        if user is None:
            raise ValueError(f"User {user_name} does not exist.")
        room = session.scalar(select(RoomModel).where(RoomModel.number == room_number))
        if room is None:
            raise ValueError(f"Room {room_number} does not exist.")
        # Kolizja jest sprawdzana w tej samej sesji, w której zapisujemy rezerwację.
        if not _room_is_free(session, room.id, date_from, date_to):
            raise ValueError(f"Room {room_number} is not available in this period.")
        reservation = ReservationModel(
            user_id=user.id,
            room_id=room.id,
            date_from=date_from,
            date_to=date_to,
        )
        session.add(reservation)
        session.commit()
        return reservation.from_model(user_name=user.name, room_number=room.number)


def list_user_reservations(engine: Engine, user_name: str) -> list[Reservation]:
    """Return one user's reservations ordered by arrival date."""
    # Zwraca tylko rezerwacje wskazanego konta, od najwcześniejszego terminu.
    # Zwraca rezerwacje jednego użytkownika posortowane po dacie przyjazdu.
    with Session(engine) as session:
        user = session.scalar(
            select(UserModel).where(UserModel.name == normalize_name(user_name))
        )
        if user is None:
            raise ValueError(f"User {user_name} does not exist.")
        rows = session.execute(
            select(ReservationModel, RoomModel.number)
            .join(RoomModel, ReservationModel.room_id == RoomModel.id)
            .where(ReservationModel.user_id == user.id)
            .order_by(ReservationModel.date_from, ReservationModel.id)
        ).all()
        return [
            reservation.from_model(user_name=user.name, room_number=number)
            for reservation, number in rows
        ]


def list_all_reservations(engine: Engine) -> list[Reservation]:
    """Return all reservations with their associated display names."""
    # Zwraca rezerwacje wszystkich kont wraz z nazwą użytkownika i numerem pokoju.
    # Zwraca wszystkie rezerwacje (dla panelu admina).
    with Session(engine) as session:
        rows = session.execute(
            select(ReservationModel, UserModel.name, RoomModel.number)
            .join(UserModel, ReservationModel.user_id == UserModel.id)
            .join(RoomModel, ReservationModel.room_id == RoomModel.id)
            .order_by(ReservationModel.date_from, ReservationModel.id)
        ).all()
        return [
            reservation.from_model(user_name=name, room_number=number)
            for reservation, name, number in rows
        ]


def cancel_reservation(engine: Engine, user_name: str, reservation_id: int) -> bool:
    """Cancel a reservation if it belongs to the given user."""
    # Usuwa rezerwację tylko wtedy, gdy należy do wskazanego użytkownika.
    # Anuluje rezerwację, ale tylko jeśli należy do podanego użytkownika.
    with Session(engine) as session:
        user = session.scalar(
            select(UserModel).where(UserModel.name == normalize_name(user_name))
        )
        if user is None:
            raise ValueError(f"User {user_name} does not exist.")
        reservation = session.get(ReservationModel, reservation_id)
        if reservation is None:
            return False
        if reservation.user_id != user.id:
            raise ValueError("You can only cancel your own reservations.")
        session.delete(reservation)
        session.commit()
        return True


# =====================================================================================
#                                  PARSING (CFG)
# =====================================================================================
@dataclass
class Intent:
    """A parsed command kind and its extracted parameters."""

    # Rodzaj zapytania (nazwa reguły z gramatyki) i jego parametry.
    kind: str
    params: dict[str, str] = field(default_factory=dict)


class IntentTransformer(Transformer[Token, Intent]):
    """Convert Lark parse trees into command intents."""

    # Zamienia dopasowane reguły gramatyki na polecenia z parametrami.

    def start(self, children: list[Intent]) -> Intent:
        """Return the intent produced by the start rule."""
        return children[0]

    def room_number(self, children: list[object]) -> str:
        """Extract a room number from its parse node."""
        return str(children[0])

    def user_name(self, children: list[object]) -> str:
        """Extract a user name from its parse node."""
        return str(children[0])

    def date_range(self, children: list[object]) -> dict[str, str]:
        """Extract the start and end dates from a date-range node."""
        # Dzieci: FROM, DATE, TO, DATE.
        return {"date_from": str(children[1]), "date_to": str(children[3])}

    def price_question(self, children: list[object]) -> Intent:
        """Create an intent for a room-price question."""
        return Intent("price", {"room": str(children[-1])})

    def availability_question(self, children: list[object]) -> Intent:
        """Create an intent for a room-availability question."""
        return Intent("availability", {"room": str(children[-3]), **children[-1]})  # type: ignore[dict-item]

    def available_rooms_question(self, children: list[object]) -> Intent:
        """Create an intent to list rooms available for a date range."""
        return Intent("available_rooms", dict(children[-1]))  # type: ignore[call-overload]

    def book_command(self, children: list[object]) -> Intent:
        """Create a booking intent."""
        return Intent("book", {"room": str(children[2]), **children[3]})  # type: ignore[dict-item]

    def my_reservations_command(self, _children: list[object]) -> Intent:
        """Create an intent to list the current user's reservations."""
        return Intent("my_reservations")

    def cancel_command(self, children: list[object]) -> Intent:
        """Create a cancellation intent with an optional reservation ID."""
        # Numer jest opcjonalny; bez niego obsługa wybierze rezerwację użytkownika.
        last = str(children[-1])
        if last.isdigit():
            return Intent("cancel", {"id": last})
        return Intent("cancel")

    def add_user_command(self, children: list[object]) -> Intent:
        """Create an intent to add a user."""
        return Intent("add_user", {"name": str(children[2])})

    def remove_user_command(self, children: list[object]) -> Intent:
        """Create an intent to remove a user."""
        return Intent("remove_user", {"name": str(children[2])})

    def add_room_command(self, children: list[object]) -> Intent:
        """Create an intent to add a room."""
        return Intent(
            "add_room",
            {
                "room": str(children[2]),
                "room_type": str(children[3]).lower(),
                "price": str(children[4]),
            },
        )

    def remove_room_command(self, children: list[object]) -> Intent:
        """Create an intent to remove a room."""
        return Intent("remove_room", {"room": str(children[2])})

    def all_reservations_command(self, _children: list[object]) -> Intent:
        """Create an intent to list all reservations."""
        return Intent("all_reservations")


def build_parser() -> Lark:
    """Load the CFG grammar and create its Lark parser."""
    # Wczytuje gramatykę CFG i tworzy parser poleceń użytkownika.
    return Lark(GRAMMAR_PATH.read_text(), start="start", lexer="dynamic")


def parse_intent(parser: Lark, text: str) -> Intent:
    """Parse input text into an intent, raising LarkError if invalid."""
    # Parsuje tekst i zwraca intencję; niepoprawne polecenie zgłasza błąd Lark.
    return IntentTransformer().transform(parser.parse(text.strip()))


# =====================================================================================
#                                  REQUEST HANDLING
# =====================================================================================
ADMIN_INTENTS = {
    "add_user",
    "remove_user",
    "add_room",
    "remove_room",
    "all_reservations",
}


def _format_reservation(reservation: Reservation) -> str:
    """Format a reservation for display in the CLI."""
    # Formatuje rezerwację do wspólnego, czytelnego zapisu na wyjściu.
    return (
        f"#{reservation.id}: room {reservation.room_number}, "
        f"{reservation.date_from} to {reservation.date_to}"
    )


def _handle_price(engine: Engine, _user: User, params: dict[str, str]) -> str:
    """Return the price details for the requested room."""
    room = retrieve_room_by_number(engine, params["room"])
    if room is None:
        return f"Room {params['room']} does not exist."
    return (
        f"Room {room.number} ({room.room_type}) costs "
        f"{room.price_per_night:.2f} per night."
    )


def _handle_availability(
    engine: Engine, _user: User, params: dict[str, str]
) -> str:
    """Report whether a room is free for the requested date range."""
    free = is_room_available(
        engine,
        params["room"],
        date.fromisoformat(params["date_from"]),
        date.fromisoformat(params["date_to"]),
    )
    state = "available" if free else "not available"
    return f"Room {params['room']} is {state} in this period."


def _handle_available_rooms(
    engine: Engine, _user: User, params: dict[str, str]
) -> str:
    """List rooms free for the requested date range."""
    rooms = list_available_rooms(
        engine,
        date.fromisoformat(params["date_from"]),
        date.fromisoformat(params["date_to"]),
    )
    if not rooms:
        return "No rooms are available in this period."
    return "Available rooms: " + ", ".join(room.number for room in rooms)


def _handle_book(engine: Engine, user: User, params: dict[str, str]) -> str:
    """Book a room for the current user."""
    reservation = add_reservation(
        engine,
        user.name,
        params["room"],
        date.fromisoformat(params["date_from"]),
        date.fromisoformat(params["date_to"]),
    )
    return f"Booked. {_format_reservation(reservation)}"


def _handle_my_reservations(
    engine: Engine, user: User, _params: dict[str, str]
) -> str:
    """List the current user's reservations."""
    reservations = list_user_reservations(engine, user.name)
    if not reservations:
        return "You have no reservations."
    return "\n".join(_format_reservation(item) for item in reservations)


def _handle_cancel(engine: Engine, user: User, params: dict[str, str]) -> str:
    """Cancel a specified reservation or the user's only reservation."""
    if "id" in params:
        if cancel_reservation(engine, user.name, int(params["id"])):
            return f"Reservation #{params['id']} cancelled."
        return f"Reservation #{params['id']} does not exist."

    reservations = list_user_reservations(engine, user.name)
    if not reservations:
        return "You have no reservations."
    if len(reservations) > 1:
        return (
            "You have multiple reservations. "
            "Specify the reservation ID, for example: cancel reservation 3"
        )
    reservation = reservations[0]
    cancel_reservation(engine, user.name, reservation.id)
    return f"Reservation #{reservation.id} cancelled."


def _handle_add_user(engine: Engine, _user: User, params: dict[str, str]) -> str:
    """Create a user account."""
    add_user(engine, User(name=params["name"]))
    return f"User {params['name']} added."


def _handle_remove_user(engine: Engine, _user: User, params: dict[str, str]) -> str:
    """Remove a user account that has no reservations."""
    if delete_user_by_name(engine, params["name"]):
        return f"User {params['name']} removed."
    return f"User {params['name']} does not exist."


def _handle_add_room(engine: Engine, _user: User, params: dict[str, str]) -> str:
    """Create a room from the parsed command parameters."""
    add_room(
        engine,
        Room(params["room"], params["room_type"], float(params["price"])),
    )
    return f"Room {params['room']} added."


def _handle_remove_room(engine: Engine, _user: User, params: dict[str, str]) -> str:
    """Remove a room that has no reservations."""
    if delete_room_by_number(engine, params["room"]):
        return f"Room {params['room']} removed."
    return f"Room {params['room']} does not exist."


def _handle_all_reservations(
    engine: Engine, _user: User, _params: dict[str, str]
) -> str:
    """List reservations across all users."""
    reservations = list_all_reservations(engine)
    if not reservations:
        return "There are no reservations."
    return "\n".join(
        f"{item.user_name}, {_format_reservation(item)}"
        for item in reservations
    )


INTENT_HANDLERS = {
    "price": _handle_price,
    "availability": _handle_availability,
    "available_rooms": _handle_available_rooms,
    "book": _handle_book,
    "my_reservations": _handle_my_reservations,
    "cancel": _handle_cancel,
    "add_user": _handle_add_user,
    "remove_user": _handle_remove_user,
    "add_room": _handle_add_room,
    "remove_room": _handle_remove_room,
    "all_reservations": _handle_all_reservations,
}


def handle_intent(engine: Engine, user: User, intent: Intent) -> str:
    """Check permissions and execute a parsed command intent."""
    # Wykonuje rozpoznane polecenie i zwraca tekst dla użytkownika.
    if intent.kind in ADMIN_INTENTS and not user.is_admin:
        return "Sorry, this command is available only to administrators."

    handler = INTENT_HANDLERS.get(intent.kind)
    if handler is None:
        return _unknown_request_message()
    return handler(engine, user, intent.params)


def answer(engine: Engine, parser: Lark, user: User, text: str) -> str:
    """Parse a CLI request and return its user-facing response."""
    # Łączy parsowanie z obsługą polecenia i zamienia znane błędy na komunikaty.
    if text.strip().lower() == "help":
        return _help_message(user)
    try:
        intent = parse_intent(parser, text)
    except LarkError:
        return _unknown_request_message()
    try:
        return handle_intent(engine, user, intent)
    except ValueError as error:
        return str(error)


# =====================================================================================
#                                       MAIN
# =====================================================================================
EXIT_COMMANDS = {"exit", "quit"}

HELP_MESSAGE = """Available commands:
- how much is room 101
- is room 101 available from 2027-12-20 to 2027-12-22
- which rooms are available from 2027-12-20 to 2027-12-22
- book room 101 from 2027-12-20 to 2027-12-22
- show my reservations
- cancel reservation 3
- cancel my reservation
- cancel reservation
Type 'exit' or 'quit' to leave."""

ADMIN_HELP_MESSAGE = """Administrator commands:
- add user marta
- remove user marta
- add room 302 double 299.99
- remove room 302
- show all reservations"""


def _help_message(user: User) -> str:
    """Return command help appropriate to the user's role."""
    if user.is_admin:
        return f"{HELP_MESSAGE}\n{ADMIN_HELP_MESSAGE}"
    return HELP_MESSAGE


def _unknown_request_message() -> str:
    """Direct users to the help command when input cannot be parsed."""
    return (
        "I don't understand your request. Type 'help' to see available commands."
    )


def main() -> None:
    """Run the interactive hotel reservation CLI."""
    # Uruchamia interaktywną pętlę konsolową dla wybranego konta.
    engine = prepare_db()
    try:
        parser = build_parser()
        name = input("Welcome to Hotel Ibis. Please enter your name: ")
        user = retrieve_user_by_name(engine, name)
        if user is None:
            print(
                "Sorry, this account does not exist. Please contact an administrator."
            )
            return

        print(f"Hello, {user.name}!")
        print("Type 'help' to see available commands.")
        print(HELP_MESSAGE)
        if user.is_admin:
            print(ADMIN_HELP_MESSAGE)
        while True:
            try:
                text = input("> ").strip()
            except EOFError, KeyboardInterrupt:
                # Ctrl+D lub Ctrl+C kończą program bez brzydkiego komunikatu błędu.
                print()
                break
            if text.lower() in EXIT_COMMANDS:
                break
            if not text:
                continue
            print(answer(engine, parser, user, text))
        print("Goodbye!")
    finally:
        # Zamyka połączenia, ale nie usuwa pliku ani zapisanych w nim danych.
        engine.dispose()


if __name__ == "__main__":
    main()
