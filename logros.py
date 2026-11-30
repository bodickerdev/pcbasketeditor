"""
Logros para el modo mánager de PC Basket 4.5.

El juego no se modifica: el editor vigila las partidas guardadas
(SAVE*/LIGAS*.DAT) y, cada vez que el usuario pulsa «Guardar» en el juego,
comprueba las condiciones de los logros. El progreso se guarda en
LOGROS.JSON, en la carpeta del juego.

Formato conocido de LIGAS*.DAT (ver FORMATO_DBC.md, «Partidas guardadas»):
    0x0000  u32   año de la temporada
    0x0020  612   calendario: 34 jornadas x 9 partidos (pares de equipos 0-17)
    0x0286  u8    jornada que toca jugar (1 al empezar; jugadas = valor - 1)
    0x051C  50 bloques de 0x52C bytes, uno por equipo (mismo orden que el DBC)
            +0x0C  nombre del mánager (" Ordenador " = equipo de la CPU)
            +0x38  12 jugadores de 0x68 bytes; el primer byte 0xFF cierra la lista
                   +0 índice del jugador en su equipo ORIGINAL del DBC
                   +1 equipo original
                   +2 dorsal
    0x0280  4     títulos de la temporada anterior: +1 campeón de liga,
                  +3 subcampeón (03 01 0C 00 = valores de 1996, sin datos)
                  Estadísticas del jugador (en su registro de 0x68 bytes):
                   +0x20 liga regular, +0x38 playoffs, +0x50 Europa; 24 bytes cada
                   bloque: 10 x u16 (robos, TL, T2, T3 anotados; TL, T2, T3
                   intentados; rebotes, tapones, asistencias) y u32 de tiempo jugado
    0x11452 122   cuadro de playoffs: 4 cuartos (2 equipos + 3 partidos), 2 semis
                  y final (2 equipos + 5 partidos); partido = 2 x u16, FFFF = sin jugar
    0x119E2 612   resultados de la liga regular: 34 jornadas x 9 partidos x 2 bytes
                  (tanteo del 1.º y del 2.º equipo del calendario; 0-0 = sin jugar)
    final   4     Copa de Europa: campeón, subcampeón, ?, 0x28 (FF = sin decidir)
"""
from __future__ import annotations

import datetime
import glob
import json
import os
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set

N_TEAMS = 50
N_ACB = 18
TEAMS_OFS = 0x51C
TEAM_SIZE = 0x52C
MANAGER_OFS = 0x0C
ROSTER_OFS = 0x38
PLAYER_SIZE = 0x68
MAX_PLAYERS = 12
CPU_NAME = "Ordenador"
CALENDAR_OFS = 0x20
ROUND_OFS = 0x286
SCORES_OFS = 0x119E2
N_ROUNDS = 34
GAMES_PER_ROUND = N_ACB // 2
MAX_LOSSES_IRON = 4     # «Mano de hierro»: menos de 5 derrotas
CORUNA = 8          # Leyma Coruña (equipo 8 del DBC)
NBA_STARS = 50      # ESTRELLAS NBA: sus fichajes llevan 50 como equipo de origen

TITLES_OFS = 0x280
TITLES_DEFAULT = bytes([0x03, 0x01, 0x0C, 0x00])   # los de 1996: aún no hay campeón
TITLE_CHAMPION, TITLE_RUNNER_UP = 1, 3   # confirmado: Breogán campeón, Madrid subcampeón
LEAGUE_STATS_OFS = 0x20     # dentro del registro del jugador
STAT_FT, STAT_2P, STAT_3P, STAT_REB, STAT_BLK = 1, 2, 3, 7, 8
LEAD_POINTS, LEAD_BLOCKS, LEAD_REBOUNDS = 0, 1, 2   # posiciones en SaveTeam.league_stats
PLAYOFFS_OFS = 0x11452
PLAYOFFS_SIZE = 4 * (2 + 3 * 4) + 3 * (2 + 5 * 4)
NO_SCORE = 0xFFFF
EURO_END_MARK = 0x28        # último byte del archivo
NO_TEAM = 0xFF

SNIPER_THREES = 10          # «Francotirador»: triples de tu equipo en un partido jugado
SHOOTER_THREES = 20         # «Raza Blanca Tirador»: lo mismo, pero 20
BLOCKS_KING = 10            # «El rey de las chapas»: tapones de tu equipo en un partido jugado
MAX_STAT_STEP = 3           # más subida que esto entre dos lecturas = datos raros
LIVE_THREES, LIVE_BLOCKS = 1, 2   # posiciones en cada ficha de LiveMatch.sides

PROGRESS_FILE = "LOGROS.JSON"


# --------------------------------------------------------------------------
# Lectura de la partida guardada
# --------------------------------------------------------------------------
@dataclass
class SaveTeam:
    index: int
    manager: str
    roster: List[tuple] = field(default_factory=list)   # (equipo original, índice)
    league_stats: List[tuple] = field(default_factory=list)  # (puntos, tapones, rebotes), mismo orden

    @property
    def human(self) -> bool:
        return bool(self.manager) and self.manager != CPU_NAME


@dataclass
class Game:
    round: int
    home: int
    away: int
    home_pts: int
    away_pts: int

    @property
    def played(self) -> bool:
        return self.home_pts + self.away_pts > 0

    def won(self, team: int) -> bool:
        return self.played and (
            (team == self.home and self.home_pts > self.away_pts) or
            (team == self.away and self.away_pts > self.home_pts))

    def involves(self, team: int) -> bool:
        return team in (self.home, self.away)


@dataclass
class Series:
    """Eliminatoria de los playoffs (cuartos al mejor de 3; semis y final, de 5)."""
    team_a: int
    team_b: int
    results: List[tuple]          # (tanteo a, tanteo b) de los partidos jugados
    needed: int                   # victorias para pasar

    def winner(self) -> Optional[int]:
        wa = sum(a > b for a, b in self.results)
        wb = sum(b > a for a, b in self.results)
        if wa >= self.needed:
            return self.team_a
        if wb >= self.needed:
            return self.team_b
        return None


def parse_playoffs(raw: bytes) -> List[Series]:
    """Cuadro de playoffs: 4 cuartos, 2 semifinales y la final."""
    out, pos = [], 0
    for games in (3, 3, 3, 3, 5, 5, 5):
        a, b = raw[pos], raw[pos + 1]
        results = []
        for g in range(games):
            p = pos + 2 + 4 * g
            sa = int.from_bytes(raw[p:p + 2], "little")
            sb = int.from_bytes(raw[p + 2:p + 4], "little")
            if sa != NO_SCORE and sb != NO_SCORE:
                results.append((sa, sb))
        out.append(Series(a, b, results, games // 2 + 1))
        pos += 2 + 4 * games
    return out


def parse_euro_end(raw: bytes) -> Optional[int]:
    """Campeón de la Copa de Europa a partir de los 4 bytes finales."""
    if len(raw) != 4 or raw[3] != EURO_END_MARK or raw[0] >= N_TEAMS:
        return None
    return raw[0]


@dataclass
class LeagueSave:
    path: str
    year: int
    teams: List[SaveTeam]
    games: List[Game] = field(default_factory=list)   # liga regular, en orden
    titles: bytes = TITLES_DEFAULT                     # 0x280: títulos de la temporada anterior
    playoffs: List[Series] = field(default_factory=list)
    euro_champion: Optional[int] = None

    @classmethod
    def load(cls, path: str) -> "LeagueSave":
        with open(path, "rb") as f:
            return cls.parse(f.read(), path)

    @classmethod
    def parse(cls, d: bytes, path: str = "") -> "LeagueSave":
        if len(d) < TEAMS_OFS + N_TEAMS * TEAM_SIZE:
            raise ValueError("partida incompleta")
        year = int.from_bytes(d[0:4], "little")
        teams = []
        for t in range(N_TEAMS):
            b = TEAMS_OFS + t * TEAM_SIZE
            raw = d[b + MANAGER_OFS:b + ROSTER_OFS].split(b"\0")[0]
            st = SaveTeam(t, raw.decode("cp850", "replace").strip())
            for k in range(MAX_PLAYERS):
                p = b + ROSTER_OFS + k * PLAYER_SIZE
                if d[p] == 0xFF:
                    break
                st.roster.append((d[p + 1], d[p]))
                s = p + LEAGUE_STATS_OFS

                def stat(i, s=s):
                    return int.from_bytes(d[s + 2 * i:s + 2 * i + 2], "little")
                pts = stat(STAT_FT) + 2 * stat(STAT_2P) + 3 * stat(STAT_3P)
                st.league_stats.append((pts, stat(STAT_BLK), stat(STAT_REB)))
            teams.append(st)
        games = []
        playoffs: List[Series] = []
        euro = None
        if len(d) >= SCORES_OFS + N_ROUNDS * N_ACB:
            for r in range(N_ROUNDS):
                for k in range(GAMES_PER_ROUND):
                    c = CALENDAR_OFS + r * N_ACB + 2 * k
                    sc = SCORES_OFS + r * N_ACB + 2 * k
                    games.append(Game(r + 1, d[c], d[c + 1], d[sc], d[sc + 1]))
            playoffs = parse_playoffs(d[PLAYOFFS_OFS:PLAYOFFS_OFS + PLAYOFFS_SIZE])
            euro = parse_euro_end(d[-4:])
        return cls(path, year, teams, games, bytes(d[TITLES_OFS:TITLES_OFS + 4]),
                   playoffs, euro)

    def rounds_played(self) -> int:
        return len({g.round for g in self.games if g.played})

    def regular_season_over(self) -> bool:
        return bool(self.games) and all(g.played for g in self.games)

    def record(self, team: int) -> tuple:
        """(victorias, derrotas) en la liga regular."""
        mine = [g for g in self.games if g.played and g.involves(team)]
        w = sum(g.won(team) for g in mine)
        return w, len(mine) - w

    def human_teams(self) -> List[SaveTeam]:
        return [t for t in self.teams if t.human]

    def playoff_teams(self) -> Set[int]:
        """Los 8 de los playoffs, solo cuando el cuadro es de esta temporada."""
        if not self.regular_season_over() or len(self.playoffs) < 4:
            return set()
        teams = {x for s in self.playoffs[:4] for x in (s.team_a, s.team_b)}
        return teams if len(teams) == 8 and max(teams) < N_ACB else set()

    def league_champion(self) -> Optional[int]:
        """Campeón de liga: el ganador de la final o, ya en la temporada
        siguiente, el que el juego anota en 0x281."""
        if self.playoff_teams():
            w = self.playoffs[6].winner()
            if w is not None:
                return w
        if self.titles != TITLES_DEFAULT and self.titles[TITLE_CHAMPION] < N_ACB:
            return self.titles[TITLE_CHAMPION]
        return None

    def league_finalists(self) -> Set[int]:
        """Campeón y subcampeón anotados al pasar de temporada."""
        if self.titles == TITLES_DEFAULT:
            return set()
        return {self.titles[i] for i in (TITLE_CHAMPION, TITLE_RUNNER_UP)
                if self.titles[i] < N_ACB}

    def league_leader(self, stat: int) -> Set[int]:
        """Equipos (0-17) que tienen al líder de la liga regular en esa
        estadística (LEAD_POINTS, LEAD_BLOCKS o LEAD_REBOUNDS); varios si hay empate."""
        best, teams = 0, set()
        for t in self.teams[:N_ACB]:
            for line in t.league_stats:
                if line[stat] > best:
                    best, teams = line[stat], {t.index}
                elif line[stat] == best and best:
                    teams.add(t.index)
        return teams


@dataclass
class LiveMatch:
    """Partido que se está jugando en la cancha (leído de la memoria del juego)."""
    teams: tuple            # (local, visitante), índices del DBC
    score: tuple            # (local, visitante)
    sides: List[List[tuple]]   # por lado, los 5 en pista: (nombre, triples, tapones)


class StatCounter:
    """Una cifra (triples, tapones...) de cada equipo en el partido jugado que
    se está viendo.

    Las fichas de la memoria son las de los 5 jugadores en pista, y las cifras
    del que se sienta desaparecen. Por eso se suma cada subida del contador
    de una ficha mientras siga el mismo jugador; en los cambios no se suma nada.
    Si la cifra no se puede leer (None), el total se queda en 0."""

    def __init__(self, field: int):
        self.field = field
        self.match: Optional[LiveMatch] = None
        self.totals = [0, 0]

    def _value(self, slot: tuple) -> int:
        v = slot[self.field] if len(slot) > self.field else None
        return v or 0

    def update(self, m: LiveMatch) -> tuple:
        prev = self.match
        if prev is None or prev.teams != m.teams or sum(m.score) < sum(prev.score):
            # partido nuevo: lo que ya hubiera en las fichas también cuenta
            self.totals = [sum(self._value(p) for p in side) for side in m.sides]
        else:
            for s in range(2):
                for a, b in zip(prev.sides[s], m.sides[s]):
                    step = self._value(b) - self._value(a)
                    if a[0] == b[0] and 0 < step <= MAX_STAT_STEP:
                        self.totals[s] += step
        self.match = m
        return tuple(self.totals)


# --------------------------------------------------------------------------
# Logros
# --------------------------------------------------------------------------
@dataclass
class Achievement:
    id: str
    name: str
    description: str
    check: Optional[Callable[[LeagueSave], bool]] = None   # None = aún no se detecta
    live_match: bool = False    # se detecta en directo durante un partido jugado
    pending: bool = False       # aún no se puede detectar (se muestra «en preparación»)


def _signed_someone(s: LeagueSave) -> bool:
    return any(orig != t.index for t in s.human_teams() for orig, _ in t.roster)


def _signed_nba_star(s: LeagueSave) -> bool:
    return any(orig == NBA_STARS for t in s.human_teams() for orig, _ in t.roster)


def _sold_someone(s: LeagueSave) -> bool:
    mine = {t.index for t in s.human_teams()}
    return any(orig in mine and t.index != orig
               for t in s.teams for orig, _ in t.roster)


def _won_a_game(s: LeagueSave) -> bool:
    return any(s.record(t.index)[0] > 0 for t in s.human_teams() if t.index < N_ACB)


def _iron_hand(s: LeagueSave) -> bool:
    return s.regular_season_over() and any(
        s.record(t.index)[1] <= MAX_LOSSES_IRON for t in s.human_teams() if t.index < N_ACB)


def _mine(s: LeagueSave) -> Set[int]:
    return {t.index for t in s.human_teams()}


def _in_playoffs(s: LeagueSave) -> bool:
    return bool(_mine(s) & (s.playoff_teams() | s.league_finalists()))


def _league_title(s: LeagueSave, only: Optional[int] = None) -> bool:
    c = s.league_champion()
    return c is not None and c in _mine(s) and (only is None or c == only)


def _euro_title(s: LeagueSave, only: Optional[int] = None) -> bool:
    c = s.euro_champion
    return c is not None and c in _mine(s) and (only is None or c == only)


def _leader(stat: int) -> Callable[[LeagueSave], bool]:
    return lambda s: s.regular_season_over() and bool(_mine(s) & s.league_leader(stat))


ACHIEVEMENTS: List[Achievement] = [
    Achievement("primera_victoria", "La suerte del rookie",
                "Gana tu primer partido de liga.", _won_a_game),
    Achievement("fichaje", "Nuevo jugón en el equipo",
                "Haz un fichaje.", _signed_someone),
    Achievement("sueno_americano", "El sueño americano",
                "Ficha a un jugador de ESTRELLAS NBA.", _signed_nba_star),
    Achievement("venta", "Hasta la vista baby",
                "Vende un jugador.", _sold_someone),
    Achievement("playoffs", "Entre los elegidos",
                "Clasifícate para los playoffs.", _in_playoffs),
    Achievement("liga", "Gigante del baloncesto",
                "Gana la liga.", _league_title),
    Achievement("europa", "A hombros de gigantes",
                "Gana la Copa de Europa.", _euro_title),
    Achievement("max_anotador", "Jugón",
                "Ten al máximo anotador de la liga al final de la temporada.", _leader(LEAD_POINTS)),
    Achievement("max_taponador", "Pincho de merluza",
                "Ten al jugador con más tapones de la liga al final de la temporada.",
                _leader(LEAD_BLOCKS)),
    Achievement("max_reboteador", "El techo de España",
                "Ten al máximo reboteador de la liga ACB al final de la temporada.",
                _leader(LEAD_REBOUNDS)),
    Achievement("liga_coruna", "Matagigantes",
                "Gana la liga con Leyma Coruña.", lambda s: _league_title(s, CORUNA)),
    Achievement("europa_coruna", "Matagigantes Universal",
                "Gana la Copa de Europa con Leyma Coruña.", lambda s: _euro_title(s, CORUNA)),
    Achievement("mano_hierro", "Mano de hierro",
                "Termina la liga regular con menos de 5 derrotas.", _iron_hand),
    Achievement("francotirador", "Francotirador",
                f"Mete {SNIPER_THREES} triples con tu equipo en un partido jugado "
                "en el simulador (amistoso o de liga).", live_match=True),
    Achievement("raza_blanca_tirador", "Raza Blanca Tirador",
                f"Mete {SHOOTER_THREES} triples con tu equipo en un partido jugado "
                "en el simulador (amistoso o de liga).", live_match=True),
    Achievement("rey_chapas", "El rey de las chapas",
                f"Pon {BLOCKS_KING} tapones con tu equipo en un partido jugado "
                "en el simulador (amistoso o de liga).", live_match=True),
]
BY_ID: Dict[str, Achievement] = {a.id: a for a in ACHIEVEMENTS}


def evaluate(save: LeagueSave) -> Set[str]:
    """Logros cuya condición se cumple en esta partida guardada."""
    if not save.human_teams():
        return set()
    out = set()
    for a in ACHIEVEMENTS:
        if a.check is None:
            continue
        try:
            if a.check(save):
                out.add(a.id)
        except Exception:  # noqa: BLE001 - un logro roto no debe romper los demás
            pass
    return out


# --------------------------------------------------------------------------
# Progreso (LOGROS.JSON en la carpeta del juego)
# --------------------------------------------------------------------------
def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


class Progress:
    def __init__(self, game_dir: str):
        self.path = os.path.join(game_dir, PROGRESS_FILE)
        self.since = _now()                  # solo cuentan partidas guardadas después
        self.unlocked: Dict[str, str] = {}   # id -> fecha
        self.seen: Dict[str, float] = {}     # partida -> mtime ya revisado
        self.extra: Dict[str, object] = {}   # otros ajustes (RetroArch...), se conservan
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.since = d.get("desde", self.since)
            self.unlocked = {k: v for k, v in d.get("logros", {}).items() if k in BY_ID}
            self.seen = d.get("revisadas", {})
            self.extra = {k: v for k, v in d.items()
                          if k not in ("desde", "logros", "revisadas")}
        except (OSError, ValueError):
            self.save()

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"desde": self.since, "logros": self.unlocked,
                       "revisadas": self.seen, **self.extra}, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    def reset(self):
        self.since, self.unlocked, self.seen = _now(), {}, {}
        self.save()

    def unlock(self, ids) -> List[str]:
        new = [i for i in ids if i not in self.unlocked]
        for i in new:
            self.unlocked[i] = _now()
        return new


class Watcher:
    """Revisa las partidas guardadas que han cambiado desde la última vez."""

    def __init__(self, game_dir: str):
        self.game_dir = game_dir
        self.progress = Progress(game_dir)
        self.live_key = None            # liga que se está leyendo de la memoria
        self.live_baseline: Set[str] = set()
        self.threes = StatCounter(LIVE_THREES)
        self.blocks = StatCounter(LIVE_BLOCKS)

    def saves(self) -> List[str]:
        return sorted(glob.glob(os.path.join(self.game_dir, "SAVE*", "LIGAS*.DAT")))

    def poll(self) -> List[str]:
        """Devuelve los ids de los logros recién conseguidos."""
        since = datetime.datetime.fromisoformat(self.progress.since).timestamp()
        new, changed = [], False
        for path in self.saves():
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            key = os.path.relpath(path, self.game_dir).upper()
            if mtime <= since or self.progress.seen.get(key) == mtime:
                continue
            try:
                save = LeagueSave.load(path)
            except (OSError, ValueError):
                continue        # el juego aún está escribiendo: se reintenta luego
            self.progress.seen[key] = mtime
            changed = True
            new += self.progress.unlock(evaluate(save))
        if changed:
            self.progress.save()
        return new

    def poll_live(self, save: Optional[LeagueSave]) -> List[str]:
        """Liga leída de la memoria del juego. Solo cuenta lo que pasa mientras
        se vigila: lo que ya se cumplía al cargar la liga no desbloquea nada
        (eso lo comprueban las partidas guardadas)."""
        if save is None or not save.human_teams():
            return []
        key = (tuple((t.index, t.manager) for t in save.human_teams()),
               tuple((g.home, g.away) for g in save.games))
        now = evaluate(save)
        if key != self.live_key:
            self.live_key, self.live_baseline = key, now
            return []
        new = self.progress.unlock(now - self.live_baseline)
        self.live_baseline |= now
        if new:
            self.progress.save()
        return new

    def poll_match(self, match: Optional[LiveMatch],
                   league: Optional[LeagueSave] = None) -> List[str]:
        """Partido jugado leído de la memoria. Aún no se sabe qué lado controla
        el jugador: el orden de las fichas no siempre es el de los equipos de la
        cabecera (en un amistoso Burgos-Joventut, la Joventut iba primero en las
        fichas y en el marcador). Por eso cuentan los dos lados."""
        if match is None:
            return []
        threes = max(self.threes.update(match))
        blocks = max(self.blocks.update(match))
        ids = [i for i, v, n in (("francotirador", threes, SNIPER_THREES),
                                 ("raza_blanca_tirador", threes, SHOOTER_THREES),
                                 ("rey_chapas", blocks, BLOCKS_KING)) if v >= n]
        if not ids:
            return []
        new = self.progress.unlock(ids)
        if new:
            self.progress.save()
        return new
