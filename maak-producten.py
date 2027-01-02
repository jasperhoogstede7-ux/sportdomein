"""Maakt de productlijst van de app uit Open Food Facts en NEVO.

  python maak-producten.py off      <ruw.tsv>              streamt de export (1,6 GB) en bewaart alleen Nederland
  python maak-producten.py vernieuw <ruw.tsv> <map>        maakt daar de volgende producten-off-<nummer>.tsv en past producten.json aan
  python maak-producten.py nevo     <nevo.csv> <uit.tsv>   alleen bij een nieuwe NEVO; zet het nummer daarna zelf in producten.json

De eerste twee draaien elke maand vanzelf op GitHub. NEVO (CC BY 4.0) komt van https://www.rivm.nl/form/nevo-online-gegevensbestand-2.
Open Food Facts valt onder de ODbL; daarom blijven het twee losse bestanden.
"""
import collections, csv, datetime, gzip, html, io, json, os, re, sys, urllib.request

URL = 'https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz'
VELDEN = ['code', 'product_name', 'generic_name', 'categories_tags', 'brands', 'stores', 'unique_scans_n', 'completeness', 'energy-kcal_100g', 'energy-kj_100g', 'energy_100g', 'proteins_100g', 'carbohydrates_100g', 'fat_100g']
csv.field_size_limit(10 ** 9)


def off(uit):
    r = urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'productlijst/1.0'}), timeout=120)
    t = io.TextIOWrapper(gzip.GzipFile(fileobj=r), encoding='utf-8', errors='replace', newline='\n')
    kop = next(t).rstrip('\n').split('\t'); pos = [kop.index(v) for v in VELDEN]; land = kop.index('countries_tags'); n = m = 0
    with open(uit, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(VELDEN) + '\n')
        for regel in t:
            n += 1
            if 'en:netherlands' not in regel: continue
            d = regel.rstrip('\n').split('\t')
            if len(d) != len(kop) or 'en:netherlands' not in d[land].split(','): continue
            f.write('\t'.join(d[i] for i in pos) + '\n'); m += 1
    print(n, 'gelezen,', m, 'Nederland')


def getal(s):
    try: return float(str(s).replace(',', '.'))
    except ValueError: return None


def kort(n):
    return f'{n:.1f}'.rstrip('0').rstrip('.')


def schoon(s):
    return re.sub(r'\s+', ' ', html.unescape(s)).strip()


def regel(code, naam, extra, kcal, e, k, v):
    return '\t'.join([code, naam, extra, str(round(kcal)), kort(e), kort(k), kort(v)])


# Productsoort uit Open Food Facts, de eerste die past wint. Komt achter een naam die alleen een smaak of basiswoord is.
SOORT = [('chewing-gum', 'kauwgom'), ('chocolate', 'chocolade'), ('ice-cream', 'ijs'), ('crisps', 'chips'), ('crackers', 'crackers'), ('biscuits', 'koek'), ('candies', 'snoep'), ('confectioneries', 'snoep'),
         ('breakfast-cereals', 'ontbijtgranen'), ('mueslis', 'muesli'), ('bars', 'reep'), ('protein-shakes', 'eiwitshake'), ('soups', 'soep'), ('broths', 'bouillon'), ('jams', 'jam'), ('sweet-spreads', 'zoet beleg'),
         ('syrups', 'siroop'), ('teas', 'thee'), ('coffees', 'koffie'), ('juices', 'sap'), ('sodas', 'frisdrank'), ('beverages', 'drank'), ('noodles', 'noedels'), ('mayonnaises', 'mayonaise'), ('hummus', 'hummus'), ('sauces', 'saus'),
         ('vegetable-oils', 'olie'), ('herbs-and-spices', 'kruiden'), ('yogurts', 'yoghurt'), ('quarks', 'kwark'), ('puddings', 'toetje'), ('desserts', 'toetje'), ('cheeses', 'kaas'), ('appetizers', 'borrelsnack')]
SMAAK = set('naturel vanille original classic chocolade puur melk wit karamel caramel appel appels peer ananas banaan aardbeien frambozen bosvruchten bosbessen citroen kersen kip rundvlees paprika knoflook kerrie gember groente mint munt aardbei framboos kers perzik mango limoen sinaasappel kokos hazelnoot pistache pinda cheese salt zout zeezout barbecue bbq chili pesto bieslook tomaat basilicum truffel cappuccino mokka tropical'.split())
DROOG = set('spaghetti lasagne mihoen mungbonen couscous risotto macaroni penne fusilli tagliatelle rijst linzen kikkererwten quinoa bulgur'.split())
DRANK = re.compile(r'alcoholic|wines|beers|spirits|liqueurs|ciders')
ZOETJE = re.compile(r'chewing-gum|confectioner|candies|sweeteners|sugar-free|bars')


def energie(kcal, kj, e, k, v, soort):
    """Calorieen die kloppen met eiwit, koolhydraten en vet, of None. Vaak is kJ in het vak van kcal gezet."""
    som = 4 * e + 4 * k + 9 * v
    past = lambda x: x is not None and 0 <= x <= 905 and (x <= 1.35 * som + 45 or (x <= 1.6 * som + 300 and DRANK.search(soort))) and (x >= 0.75 * som - 25 or (x >= 0.45 * som - 20 and ZOETJE.search(soort)))
    for x in (kcal, kj / 4.184 if kj is not None else None, kcal / 4.184 if kcal is not None else None):
        if past(x): return x
    return None


def lees_off(pad, basis):
    """basis: {woord: (laagste, hoogste kcal)} uit NEVO, om namen te vinden die alleen een smaak zijn."""
    uit = []; t = collections.Counter(); rijen = csv.DictReader(open(pad, encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE)
    for r in rijen:
        naam = schoon(r['product_name'])[:60]; soort = r['categories_tags']; e, k, v = (getal(r[x]) for x in ('proteins_100g', 'carbohydrates_100g', 'fat_100g')); kcal0 = getal(r['energy-kcal_100g']); kj = getal(r['energy-kj_100g']); kj = getal(r['energy_100g']) if kj is None else kj
        if not naam or not r['code'].isdigit() or None in (e, k, v) or (kcal0 is None and kj is None): t['onvolledig'] += 1; continue
        if min(e, k, v) < 0 or e + k + v > 105: t['weg: onmogelijke waarden'] += 1; continue
        kcal = energie(kcal0, kj, e, k, v, soort)
        if kcal is None: t['weg: calorieen kloppen niet'] += 1; continue
        if kcal0 is not None and abs(kcal - kcal0) > 1: t['hersteld: calorieen'] += 1
        woord = naam.lower(); verberg = ''
        if woord in basis or woord in SMAAK:
            laag, hoog = basis.get(woord, (0, 950)); vreemd = kcal > hoog * 1.5 + 40 or kcal < laag * 0.5 - 30; label = next((n for tag, n in SOORT if re.search(rf'(:|(?<!-and)-){tag}s?(,|$)', soort)), '')
            if woord in DROOG and 300 <= kcal <= 400: naam += ' (ongekookt)'; t['naam aangevuld'] += 1
            elif label and label not in woord and not woord.endswith(label) and (vreemd or woord in SMAAK): naam += f' ({label})'; t['naam aangevuld'] += 1
            elif vreemd and not label: verberg = '-'; t['verborgen: past niet bij de naam'] += 1
        merk = schoon((r['brands'] or r['stores']).split(',')[0])[:40]
        uit.append((-(getal(r['unique_scans_n']) or 0), -(getal(r['completeness']) or 0), regel(r['code'].lstrip('0'), naam, merk, kcal, e, k, v) + ('\t-' if verberg else '')))
    print(dict(t)); return [x[2] for x in sorted(uit)]


AFK = {'m': 'met', 'z': 'zonder', 'v': 'van', 'gem': 'gemiddeld', 'hv': 'halfvolle', 'obv': 'op basis van', 'vlb': 'vloeibaar', 'vit': 'vitamine', 'ca': 'circa'}


def nevo_naam(n):
    # "Ei kippen- rauw gem" wordt "Kippenei rauw gemiddeld"
    w = schoon(n).split(' ')
    if len(w) > 1 and re.fullmatch(r"[^\W\d]{2,}-", w[1]) and w[0].isalpha(): w = [(w[1][:-1] + w[0]).capitalize()] + w[2:]
    return ' '.join(AFK.get(x, x) for x in w)


def lees_nevo(pad):
    uit = []
    for r in csv.DictReader(open(pad, encoding='utf-8-sig'), delimiter='|'):
        n = r['Voedingsmiddelnaam/Dutch food name']; w = [getal(r[x]) for x in ('ENERCC (kcal)', 'PROT (g)', 'CHO (g)', 'FAT (g)')]
        if None in w or '100g' not in r['Hoeveelheid/Quantity'].replace(' ', ''): print('overgeslagen:', n, r['Hoeveelheid/Quantity'], w); continue
        uit.append(regel('n' + r['NEVO-code'], nevo_naam(n), schoon(n + ' ' + r['Synoniem']), *w))
    return uit


def basiswoorden(nevo):
    basis = {}
    for x in nevo:
        d = x.split('\t'); w = d[1].lower().split(' ')[0]; laag, hoog = basis.get(w, (950, 0)); basis[w] = (min(laag, int(d[3])), max(hoog, int(d[3])))
    return basis


def schrijf(pad, l):
    with open(pad, 'w', encoding='utf-8', newline='\n') as f: f.write('\n'.join(l))
    print(os.path.basename(pad), len(l))


def controle(oud, nieuw):
    """Stopt als de nieuwe lijst verdacht is, dan blijft de oude gewoon online."""
    tel = lambda l, w: sum(w in x.lower() for x in l)
    for naam, a, b in [('totaal', len(oud), len(nieuw))] + [(w, tel(oud, w), tel(nieuw, w)) for w in ('albert heijn', 'jumbo', 'kwark', 'brood')]:
        print(naam, a, '->', b)
        if b < 0.9 * a: sys.exit(f'Gestopt: {naam} is meer dan 10% kleiner geworden')


def vernieuw(ruw, map_):
    pad = lambda *x: os.path.join(map_, *x); lees = lambda f: open(pad(f), encoding='utf-8').read().split('\n'); v = json.load(open(pad('producten.json')))
    oud = lees(f"producten-off-{v['off']}.tsv"); nieuw = lees_off(ruw, basiswoorden(lees(f"producten-nevo-{v['nevo']}.tsv"))); controle(oud, nieuw)
    if oud == nieuw: return print('Niets veranderd')
    for f in os.listdir(map_):
        if re.fullmatch(r'producten-off-\d+\.tsv', f) and f != f"producten-off-{v['off']}.tsv": os.remove(pad(f))  # de vorige blijft nog een maand staan
    v['off'] += 1; schrijf(pad(f"producten-off-{v['off']}.tsv"), nieuw); v['datum'] = datetime.date.today().isoformat(); json.dump(v, open(pad('producten.json'), 'w'))


if __name__ == '__main__':
    if sys.argv[1] == 'off': off(sys.argv[2])
    elif sys.argv[1] == 'vernieuw': vernieuw(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'nevo': schrijf(sys.argv[3], lees_nevo(sys.argv[2]))
    else: sys.exit(__doc__)
