"""Core immutable model and validity rules for rectangular jigsaw assemblies."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Iterable, Mapping, Sequence


ROTATIONS = (0, 90, 180, 270)


class ValidationError(ValueError):
    """Raised when a puzzle or assembly violates the declared model."""


class Direction(str, Enum):
    NORTH = "N"
    EAST = "E"
    SOUTH = "S"
    WEST = "W"

    @property
    def index(self) -> int:
        return _DIRECTION_ORDER.index(self)

    @property
    def opposite(self) -> Direction:
        return self.rotated(180)

    def rotated(self, clockwise_degrees: int) -> Direction:
        if clockwise_degrees % 90:
            raise ValidationError("rotations must be multiples of 90 degrees")
        return _DIRECTION_ORDER[(self.index + clockwise_degrees // 90) % 4]


_DIRECTION_ORDER = (
    Direction.NORTH,
    Direction.EAST,
    Direction.SOUTH,
    Direction.WEST,
)


@dataclass(frozen=True, slots=True)
class Connector:
    """A flat edge or a named connector with polarity +1/-1."""

    profile: str | None
    polarity: int = 0

    def __post_init__(self) -> None:
        if self.profile is None:
            if self.polarity != 0:
                raise ValidationError("a flat connector must have polarity 0")
            return
        if not self.profile or self.profile == "flat":
            raise ValidationError("connector profile must be a nonempty name other than 'flat'")
        if any(character.isspace() for character in self.profile):
            raise ValidationError("connector profile names cannot contain whitespace")
        if self.polarity not in (-1, 1):
            raise ValidationError("a non-flat connector must have polarity +1 or -1")

    @property
    def is_flat(self) -> bool:
        return self.profile is None

    def compatible_with(self, other: Connector) -> bool:
        return (
            self.profile is not None
            and self.profile == other.profile
            and self.polarity == -other.polarity
        )

    @classmethod
    def parse(cls, value: str) -> Connector:
        if value == "flat":
            return cls(None, 0)
        if len(value) < 2 or value[-1] not in "+-":
            raise ValidationError(
                f"invalid connector {value!r}; expected 'flat', 'name+', or 'name-'"
            )
        return cls(value[:-1], 1 if value[-1] == "+" else -1)

    def __str__(self) -> str:
        if self.is_flat:
            return "flat"
        return f"{self.profile}{'+' if self.polarity > 0 else '-'}"


@dataclass(frozen=True, slots=True)
class Piece:
    """A physically distinct piece with connectors in local N/E/S/W order."""

    id: str
    sides: tuple[Connector, Connector, Connector, Connector]

    def __post_init__(self) -> None:
        if not self.id:
            raise ValidationError("piece id cannot be empty")
        if len(self.sides) != 4:
            raise ValidationError(f"piece {self.id!r} must have exactly four sides")
        flat_directions = [d for d in Direction if self.connector(d).is_flat]
        if len(flat_directions) > 2:
            raise ValidationError(f"piece {self.id!r} has more than two flat sides")
        if len(flat_directions) == 2:
            first, second = flat_directions
            if first.opposite == second:
                raise ValidationError(
                    f"corner piece {self.id!r} must have adjacent, not opposite, flat sides"
                )

    @classmethod
    def from_mapping(cls, piece_id: str, sides: Mapping[str, str]) -> Piece:
        expected = {direction.value for direction in Direction}
        if set(sides) != expected:
            raise ValidationError(
                f"piece {piece_id!r} must declare exactly sides {sorted(expected)}"
            )
        return cls(
            piece_id,
            tuple(Connector.parse(sides[d.value]) for d in _DIRECTION_ORDER),  # type: ignore[arg-type]
        )

    def connector(self, local_direction: Direction) -> Connector:
        return self.sides[local_direction.index]

    @property
    def flat_count(self) -> int:
        return sum(connector.is_flat for connector in self.sides)

    @property
    def boundary_class(self) -> str:
        return ("interior", "boundary", "corner")[self.flat_count]

    def exposed_connector(
        self, global_direction: Direction, clockwise_rotation: int
    ) -> Connector:
        if clockwise_rotation not in ROTATIONS:
            raise ValidationError(
                f"rotation must be one of {ROTATIONS}, got {clockwise_rotation!r}"
            )
        local_direction = global_direction.rotated(-clockwise_rotation)
        return self.connector(local_direction)

    def connectors_at_rotation(
        self, clockwise_rotation: int
    ) -> tuple[Connector, Connector, Connector, Connector]:
        """Return connectors exposed globally in N/E/S/W order."""

        return tuple(  # type: ignore[return-value]
            self.exposed_connector(direction, clockwise_rotation)
            for direction in _DIRECTION_ORDER
        )


@dataclass(frozen=True, slots=True)
class Placement:
    piece: str
    rotation: int = 0

    def __post_init__(self) -> None:
        if self.rotation not in ROTATIONS:
            raise ValidationError(
                f"rotation must be one of {ROTATIONS}, got {self.rotation!r}"
            )


@dataclass(frozen=True, slots=True)
class Assembly:
    rows: int
    columns: int
    cells: tuple[Placement, ...]

    def __post_init__(self) -> None:
        if self.rows <= 0 or self.columns <= 0:
            raise ValidationError("assembly dimensions must be positive")
        if len(self.cells) != self.rows * self.columns:
            raise ValidationError(
                f"assembly needs {self.rows * self.columns} cells, got {len(self.cells)}"
            )

    @classmethod
    def from_rows(cls, rows: Sequence[Sequence[Placement]]) -> Assembly:
        if not rows or not rows[0]:
            raise ValidationError("assembly rows cannot be empty")
        columns = len(rows[0])
        if any(len(row) != columns for row in rows):
            raise ValidationError("assembly rows must have equal length")
        return cls(len(rows), columns, tuple(cell for row in rows for cell in row))

    def at(self, row: int, column: int) -> Placement:
        return self.cells[row * self.columns + column]

    def position_map(self) -> dict[str, tuple[int, int]]:
        return {
            placement.piece: divmod(index, self.columns)
            for index, placement in enumerate(self.cells)
        }

    def orientation_map(self) -> dict[str, int]:
        return {placement.piece: placement.rotation for placement in self.cells}

    def encoding(self) -> tuple[tuple[str, int], ...]:
        return tuple((placement.piece, placement.rotation) for placement in self.cells)


SYMMETRY_ROTATION = {
    "identity": 0,
    "rotate_90": 90,
    "rotate_180": 180,
    "rotate_270": 270,
}


@dataclass(frozen=True, slots=True)
class Puzzle:
    rows: int
    columns: int
    pieces: tuple[Piece, ...]
    allowed_rotations: tuple[int, ...] = ROTATIONS
    symmetries: tuple[str, ...] = ("identity",)
    _piece_by_id: Mapping[str, Piece] = field(
        init=False, repr=False, compare=False, hash=False
    )

    def __post_init__(self) -> None:
        if self.rows < 2 or self.columns < 2:
            raise ValidationError("the standard rectangular model requires at least 2x2 cells")
        if len(self.pieces) != self.rows * self.columns:
            raise ValidationError(
                f"puzzle needs {self.rows * self.columns} pieces, got {len(self.pieces)}"
            )
        piece_ids = [piece.id for piece in self.pieces]
        if len(set(piece_ids)) != len(piece_ids):
            raise ValidationError("piece ids must be unique")
        object.__setattr__(
            self,
            "_piece_by_id",
            MappingProxyType(dict(zip(piece_ids, self.pieces))),
        )
        expected_classes = {
            "corner": 4,
            "boundary": 2 * self.rows + 2 * self.columns - 8,
            "interior": (self.rows - 2) * (self.columns - 2),
        }
        actual_classes = {
            name: sum(piece.boundary_class == name for piece in self.pieces)
            for name in expected_classes
        }
        if actual_classes != expected_classes:
            raise ValidationError(
                "piece boundary-class populations do not match the board: "
                f"expected {expected_classes}, got {actual_classes}"
            )

        rotations = tuple(dict.fromkeys(self.allowed_rotations))
        if not rotations or any(rotation not in ROTATIONS for rotation in rotations):
            raise ValidationError(f"allowed_rotations must be a nonempty subset of {ROTATIONS}")
        object.__setattr__(self, "allowed_rotations", rotations)

        symmetries = tuple(dict.fromkeys(self.symmetries))
        if not symmetries or "identity" not in symmetries:
            raise ValidationError("symmetries must contain identity")
        unknown = set(symmetries) - set(SYMMETRY_ROTATION)
        if unknown:
            raise ValidationError(f"unknown symmetries: {sorted(unknown)}")
        object.__setattr__(self, "symmetries", symmetries)
        self._validate_symmetry_group()

    def _validate_symmetry_group(self) -> None:
        degrees = {SYMMETRY_ROTATION[name] for name in self.symmetries}
        if (90 in degrees or 270 in degrees) and self.rows != self.columns:
            raise ValidationError("90/270-degree board symmetries require a square board")
        for first in degrees:
            for second in degrees:
                if (first + second) % 360 not in degrees:
                    raise ValidationError("selected symmetries must be closed under composition")
        allowed = set(self.allowed_rotations)
        for orientation in allowed:
            for degree in degrees:
                if (orientation + degree) % 360 not in allowed:
                    raise ValidationError(
                        "selected board symmetries must preserve allowed_rotations"
                    )

    @property
    def piece_by_id(self) -> Mapping[str, Piece]:
        return self._piece_by_id

    @property
    def internal_adjacency_count(self) -> int:
        return self.rows * (self.columns - 1) + self.columns * (self.rows - 1)

    def exposed_connector(
        self, placement: Placement, global_direction: Direction
    ) -> Connector:
        piece = self.piece_by_id.get(placement.piece)
        if piece is None:
            raise ValidationError(f"unknown piece {placement.piece!r}")
        return piece.exposed_connector(global_direction, placement.rotation)

    def boundary_directions(self, row: int, column: int) -> frozenset[Direction]:
        result: set[Direction] = set()
        if row == 0:
            result.add(Direction.NORTH)
        if row == self.rows - 1:
            result.add(Direction.SOUTH)
        if column == 0:
            result.add(Direction.WEST)
        if column == self.columns - 1:
            result.add(Direction.EAST)
        return frozenset(result)

    def placement_fits_boundary(
        self, placement: Placement, row: int, column: int
    ) -> bool:
        boundary = self.boundary_directions(row, column)
        piece = self.piece_by_id.get(placement.piece)
        if piece is None:
            raise ValidationError(f"unknown piece {placement.piece!r}")
        return all(
            piece.exposed_connector(direction, placement.rotation).is_flat
            == (direction in boundary)
            for direction in Direction
        )

    def possible_rotations(
        self, piece_id: str, row: int, column: int
    ) -> tuple[int, ...]:
        """Allowed rotations placing one piece at one cell with exact flatness."""

        if not (0 <= row < self.rows and 0 <= column < self.columns):
            raise ValidationError(f"cell ({row},{column}) lies outside the board")
        if piece_id not in self.piece_by_id:
            raise ValidationError(f"unknown piece {piece_id!r}")
        return tuple(
            rotation
            for rotation in self.allowed_rotations
            if self.placement_fits_boundary(Placement(piece_id, rotation), row, column)
        )

    def possible_placements(self, row: int, column: int) -> tuple[Placement, ...]:
        """All piece-orientation pairs with the correct boundary signature at a cell."""

        return tuple(
            Placement(piece.id, rotation)
            for piece in self.pieces
            for rotation in self.possible_rotations(piece.id, row, column)
        )

    def validation_errors(self, assembly: Assembly) -> tuple[str, ...]:
        errors: list[str] = []
        if (assembly.rows, assembly.columns) != (self.rows, self.columns):
            return (
                f"assembly dimensions {assembly.rows}x{assembly.columns} do not match "
                f"puzzle dimensions {self.rows}x{self.columns}",
            )

        known_ids = set(self.piece_by_id)
        placed_ids = [placement.piece for placement in assembly.cells]
        unknown_ids = set(placed_ids) - known_ids
        missing_ids = known_ids - set(placed_ids)
        if unknown_ids:
            errors.append(f"unknown pieces: {sorted(unknown_ids)}")
        if missing_ids:
            errors.append(f"missing pieces: {sorted(missing_ids)}")
        duplicates = sorted(
            piece_id for piece_id, count in Counter(placed_ids).items() if count > 1
        )
        if duplicates:
            errors.append(f"duplicate pieces: {duplicates}")
        if errors:
            return tuple(errors)

        for index, placement in enumerate(assembly.cells):
            row, column = divmod(index, self.columns)
            if placement.rotation not in self.allowed_rotations:
                errors.append(
                    f"piece {placement.piece!r} at ({row},{column}) has disallowed "
                    f"rotation {placement.rotation}"
                )
                continue
            if not self.placement_fits_boundary(placement, row, column):
                errors.append(
                    f"piece {placement.piece!r} at ({row},{column}) has incorrect flat sides"
                )

        for row in range(self.rows):
            for column in range(self.columns):
                here = assembly.at(row, column)
                for direction, neighbor_position in (
                    (Direction.EAST, (row, column + 1)),
                    (Direction.SOUTH, (row + 1, column)),
                ):
                    neighbor_row, neighbor_column = neighbor_position
                    if neighbor_row >= self.rows or neighbor_column >= self.columns:
                        continue
                    there = assembly.at(neighbor_row, neighbor_column)
                    first = self.exposed_connector(here, direction)
                    second = self.exposed_connector(there, direction.opposite)
                    if not first.compatible_with(second):
                        errors.append(
                            f"incompatible adjacency ({row},{column}) {direction.value} "
                            f"({neighbor_row},{neighbor_column}): {first} vs {second}"
                        )
        return tuple(errors)

    def validate_assembly(self, assembly: Assembly) -> None:
        errors = self.validation_errors(assembly)
        if errors:
            raise ValidationError("; ".join(errors))

    def transform_assembly(self, assembly: Assembly, symmetry: str) -> Assembly:
        if symmetry not in self.symmetries:
            raise ValidationError(f"symmetry {symmetry!r} is not enabled for this puzzle")
        self.validate_assembly(assembly)
        degrees = SYMMETRY_ROTATION[symmetry]
        transformed: list[Placement | None] = [None] * len(assembly.cells)
        for row in range(self.rows):
            for column in range(self.columns):
                placement = assembly.at(row, column)
                if degrees == 0:
                    new_row, new_column = row, column
                elif degrees == 90:
                    new_row, new_column = column, self.rows - 1 - row
                elif degrees == 180:
                    new_row, new_column = self.rows - 1 - row, self.columns - 1 - column
                else:
                    new_row, new_column = self.columns - 1 - column, row
                transformed[new_row * self.columns + new_column] = Placement(
                    placement.piece, (placement.rotation + degrees) % 360
                )
        result = Assembly(
            self.rows,
            self.columns,
            tuple(cell for cell in transformed if cell is not None),
        )
        self.validate_assembly(result)
        return result

    def orbit(self, assembly: Assembly) -> tuple[Assembly, ...]:
        members = {self.transform_assembly(assembly, symmetry) for symmetry in self.symmetries}
        return tuple(sorted(members, key=Assembly.encoding))

    def canonicalize(self, assembly: Assembly) -> Assembly:
        return min(self.orbit(assembly), key=Assembly.encoding)


def normalize_rotations(values: Iterable[int]) -> tuple[int, ...]:
    """Public helper retained for schema and future synthesizer code."""

    rotations = tuple(dict.fromkeys(values))
    if not rotations or any(rotation not in ROTATIONS for rotation in rotations):
        raise ValidationError(f"rotations must be a nonempty subset of {ROTATIONS}")
    return rotations
