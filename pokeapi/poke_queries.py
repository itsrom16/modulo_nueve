# poke_queries.py
from __future__ import annotations
import time
from typing import Dict, List, Tuple, Optional
import requests

BASE = "https://pokeapi.co/api/v2/"

# --- Sesión con retries ------------------------------------------------------
session = requests.Session()
adapter = requests.adapters.HTTPAdapter(max_retries=3)
session.mount("https://", adapter)
session.mount("http://", adapter)

# Caché en memoria para no repetir peticiones a la misma URL en esta ejecución
_cache: Dict[str, dict] = {}

def fetch_json(url: str) -> dict:
    """GET con pequeño caché y espera cortita para no spamear la API."""
    if url in _cache:
        return _cache[url]
    resp = session.get(url, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    _cache[url] = data
    time.sleep(0.05)  # respeta un pelín la API
    return data

# Helpers de recursos ---------------------------------------------------------

def pokemon(name: str) -> dict:
    return fetch_json(f"{BASE}pokemon/{name}")

def species(name: str) -> dict:
    return fetch_json(f"{BASE}pokemon-species/{name}")

def generation(num: int) -> dict:
    return fetch_json(f"{BASE}generation/{num}")

def type_res(name: str) -> dict:
    return fetch_json(f"{BASE}type/{name}")

def pokedex(name_or_id: str) -> dict:
    return fetch_json(f"{BASE}pokedex/{name_or_id}")

def evolution_chain_by_species_name(name: str) -> dict:
    sp = species(name)
    evo_url = sp["evolution_chain"]["url"]
    return fetch_json(evo_url)

def default_pokemon_name_from_species(sp_json: dict) -> str:
    # varieties -> el que tenga is_default=True
    for v in sp_json.get("varieties", []):
        if v.get("is_default"):
            return v["pokemon"]["name"]
    # fallback: usa el primero
    return sp_json["varieties"][0]["pokemon"]["name"]

def flatten_evo_chain(chain_node: dict) -> List[List[str]]:
    """
    Devuelve TODAS las líneas evolutivas posibles (para cadenas con ramificaciones).
    [[base, evo1, evo2], [base, evo1b, evo2b], ...]
    """
    base = chain_node["species"]["name"]
    if not chain_node["evolves_to"]:
        return [[base]]
    paths = []
    for nxt in chain_node["evolves_to"]:
        for sub in flatten_evo_chain(nxt):
            paths.append([base] + sub)
    return paths

# -----------------------------------------------------------------------------
# PREGUNTAS
# -----------------------------------------------------------------------------

# 1a) ¿Cuántos Pokémon de tipo fuego existen en la región de Kanto?
def count_fire_in_kanto() -> int:
    # Kanto = Generación 1
    gen1 = generation(1)
    species_list = [s["name"] for s in gen1["pokemon_species"]]
    cnt = 0
    for sname in species_list:
        sp = species(sname)
        pname = default_pokemon_name_from_species(sp)
        p = pokemon(pname)
        types = [t["type"]["name"] for t in p["types"]]
        if "fire" in types:
            cnt += 1
    return cnt

# 1b) Nombres de tipo agua con altura > 10 (PokeAPI usa decímetros; >10 => >1m)
def tall_water_names(min_height_decimeters: int = 10) -> List[str]:
    water = type_res("water")
    out = []
    seen = set()
    for item in water["pokemon"]:
        name = item["pokemon"]["name"]
        if name in seen:
            continue
        seen.add(name)
        p = pokemon(name)
        if p.get("height", 0) > min_height_decimeters:
            out.append(p["name"])
    return sorted(out)

# 2a) Cadena evolutiva completa de un starter (elige uno)
def evolution_chain_of(starter_name: str = "charmander") -> List[List[str]]:
    evo = evolution_chain_by_species_name(starter_name)
    chains = flatten_evo_chain(evo["chain"])
    # Filtra líneas que contengan al starter (por si la cadena tiene varias bases)
    chains = [c for c in chains if starter_name in c]
    return chains

# 2b) Pokémon eléctricos que NO tienen evoluciones
def electric_without_evos() -> List[str]:
    electric = type_res("electric")
    result = []
    seen_species = set()
    for item in electric["pokemon"]:
        # item["pokemon"]["name"] es el "pokemon" (forma). Queremos la species.
        pname = item["pokemon"]["name"]
        sp = species(pname)  # species acepta nombres de pokemon también
        if sp["name"] in seen_species:
            continue
        seen_species.add(sp["name"])
        evo = fetch_json(sp["evolution_chain"]["url"])
        chain = evo["chain"]
        # Cuenta nodos de la cadena
        def count_nodes(n) -> int:
            if not n["evolves_to"]:
                return 1
            return 1 + max(count_nodes(x) for x in n["evolves_to"])
        if count_nodes(chain) == 1:
            result.append(sp["name"])
    return sorted(set(result))

# 3a) Pokémon con mayor ataque base en Johto (Generación 2)
def strongest_attack_johto() -> Tuple[str, int]:
    gen2 = generation(2)
    best_name = ""
    best_val = -1
    for sref in gen2["pokemon_species"]:
        sp = species(sref["name"])
        pname = default_pokemon_name_from_species(sp)
        p = pokemon(pname)
        attack = next((s["base_stat"] for s in p["stats"] if s["stat"]["name"] == "attack"), 0)
        if attack > best_val:
            best_val = attack
            best_name = p["name"]
    return best_name, best_val

# 3b) Pokémon con mayor velocidad que NO sea legendario (toda la API)
def fastest_non_legendary() -> Tuple[str, int]:
    # Recorremos todas las species (paginadas) y usamos su variedad por defecto.
    url = f"{BASE}pokemon-species?limit=100000"
    data = fetch_json(url)
    best_name, best_val = "", -1
    for sref in data["results"]:
        sp = fetch_json(sref["url"])
        if sp.get("is_legendary"):
            continue
        pname = default_pokemon_name_from_species(sp)
        p = pokemon(pname)
        speed = next((s["base_stat"] for s in p["stats"] if s["stat"]["name"] == "speed"), 0)
        if speed > best_val:
            best_val, best_name = speed, p["name"]
    return best_name, best_val

# 4a) Hábitat más común entre los de tipo planta
def most_common_habitat_grass() -> Tuple[str, int]:
    grass = type_res("grass")
    counts: Dict[str, int] = {}
    seen_species = set()
    for item in grass["pokemon"]:
        pname = item["pokemon"]["name"]
        sp = species(pname)  # funciona con nombre de pokemon
        if sp["name"] in seen_species:
            continue
        seen_species.add(sp["name"])
        hab = sp.get("habitat", None)
        if not hab:
            continue
        hname = hab["name"]
        counts[hname] = counts.get(hname, 0) + 1
    if not counts:
        return "desconocido", 0
    # devuelve (hábitat, cantidad)
    return max(counts.items(), key=lambda kv: kv[1])

# 4b) Pokémon con el menor peso registrado (toda la API)
def lightest_pokemon() -> Tuple[str, int]:
    # Peso en hectogramos (PokeAPI). Miramos solo formas por defecto.
    data = fetch_json(f"{BASE}pokemon?limit=100000")
    best_name, best_w = "", 10**9
    for pref in data["results"]:
        p = fetch_json(pref["url"])
        if not p.get("is_default", True):
            continue
        w = p.get("weight", None)
        if w is None:
            continue
        if w < best_w:
            best_w, best_name = w, p["name"]
    return best_name, best_w

# -----------------------------------------------------------------------------
# MAIN: ejecuta todas y muestra resultados
# -----------------------------------------------------------------------------

def main():
    print("== CLASIFICACIÓN POR TIPOS ==")
    try:
        print(f"a) Fuego en Kanto: {count_fire_in_kanto()} Pokémon")
    except Exception as e:
        print("a) Error:", e)

    try:
        names = tall_water_names(10)
        print(f"b) Agua con altura > 10 (decímetros): {len(names)}")
        print("   Ejemplos:", ", ".join(names[:10]), "..." if len(names) > 10 else "")
    except Exception as e:
        print("b) Error:", e)

    print("\n== EVOLUCIONES ==")
    try:
        chains = evolution_chain_of("charmander")  # puedes cambiar el starter
        print("a) Cadena(s) de Charmander:")
        for path in chains:
            print("   - " + " → ".join(path))
    except Exception as e:
        print("a) Error:", e)

    try:
        no_evo = electric_without_evos()
        print(f"b) Eléctricos sin evoluciones: {len(no_evo)}")
        print("   Ejemplos:", ", ".join(no_evo[:12]), "..." if len(no_evo) > 12 else "")
    except Exception as e:
        print("b) Error:", e)

    print("\n== ESTADÍSTICAS DE BATALLA ==")
    try:
        name, atk = strongest_attack_johto()
        print(f"a) Mayor ataque (Johto): {name} con {atk}")
    except Exception as e:
        print("a) Error:", e)

    try:
        name, spd = fastest_non_legendary()
        print(f"b) Más veloz no legendario: {name} con {spd}")
    except Exception as e:
        print("b) Error:", e)

    print("\n== EXTRAS ==")
    try:
        hab, n = most_common_habitat_grass()
        print(f"a) Hábitat más común en tipo planta: {hab} ({n} especies)")
    except Exception as e:
        print("a) Error:", e)

    try:
        name, w = lightest_pokemon()
        print(f"b) Menor peso registrado: {name} con {w} hectogramos")
    except Exception as e:
        print("b) Error:", e)

if __name__ == "__main__":
    main()