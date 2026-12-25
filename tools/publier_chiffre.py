"""Données du dashboard web, CHIFFRÉES avec le mot de passe de Jawed (secret GitHub DASH_MDP), publiées sur la branche « donnees ».

La page (GitHub Pages, dossier docs/) télécharge dash.bin, demande le mot de passe et déchiffre dans le navigateur :
sans le mot de passe, le fichier public est illisible (AES-256-GCM, clé tirée du mot de passe par PBKDF2-SHA256, 310 000 tours).
Contenu : stats @clipfrfilm (clipfrfilm_live.json), classement Cyclom (déjà sans pseudos des autres), clips qui cartonnent, couvertures HD.
Format de dash.bin (texte base64) : iv (12 octets) + données chiffrées (gzip du JSON).
"""
import base64, gzip, hashlib, json, os, subprocess, sys
from pathlib import Path

MDP = os.environ.get('DASH_MDP', '')
SEL = b'cyclom-stats-web-v1'   # fixe : la page peut garder la clé dérivée (pas le mot de passe)
TOURS = 310_000
ST = Path('state')


def lire(p, drive=None):
    if not (ST / p).exists() and drive:
        subprocess.run(['rclone', 'copyto', drive, str(ST / p)], capture_output=True)
    try: return json.loads((ST / p).read_text(encoding='utf-8'))
    except Exception: return None


MOI = {'clipfrfilm', 'actuclip.film', 'clip2dz', 'clipactufrdrole'}


def classement_sans_argent(cl):
    """Campagnes en cours où je suis inscrit : places, vues, clips. Aucun montant, aucun nom des autres."""
    out = []
    for c in (cl or {}).get('campagnes', []):
        lignes = c.get('lignes') or []
        moi = next((l for l in lignes if MOI & set(l.get('comptes') or [])), None)
        if c.get('terminee') or not moi or not moi.get('rv'): continue
        haut = sorted((l for l in lignes if l.get('rv') and (l['rv'] <= 10 or l is moi)), key=lambda l: l['rv'])
        out.append({'nom': c.get('nom'), 'fin': c.get('fin'), 'maj': cl.get('maj'), 'places': [
            {'rang': l['rv'], 'vues': l.get('vues'), 'clips': l.get('clips'), 'vh': l.get('vh'), 'moi': l is moi} for l in haut]})
    return out


def main():
    if not MDP: print('dashboard web : pas de mot de passe (secret DASH_MDP), étape sautée'); return
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    live = lire('clipfrfilm_live.json')
    if not live: print('dashboard web : pas de relevé'); return
    D = 'gdrive:CLIP tiktok/dashboard/'
    cov = lire('clipfrfilm_covers.json', D + 'clipfrfilm_covers.json') or {}
    images = {}
    for fichier in sorted((ST / 'couv').glob('clipfrfilm_couv_*.json')):
        images.update(json.loads(fichier.read_text(encoding='utf-8'))['c'])
    images.update(cov.get('c') or {})
    print(f'{len(images)} couvertures disponibles')
    paquet = {'v': 1, 'live': live,
              'classement': lire('cyclom_classement.json', D + 'cyclom_classement.json'),
              'campagnes': lire('cyclom_campagnes.json', D + 'cyclom_campagnes.json'),
              'covers': images,
              # autres comptes de Jawed (tools/cloud_comptes.py) + état des robots du PC (Clip tiktok/_poster/etat_robots.py) : bouton Récap
              'autres': {c: lire(c.replace('.', '_') + '_live.json') for c in ('actuclip.film', 'clip2dz', 'clipactufrdrole')},
              'robots': lire('robots.json', D + 'robots.json'),
              # Robot Studio (07/12) : tout l'état du robot de posts (Clip tiktok/_poster/tableau_donnees.py), sans argent
              'robot': lire('robot_tableau.json', D + 'robot_tableau.json')}
    paquet['autres'] = {c: v for c, v in paquet['autres'].items() if v and v.get('items')}
    if paquet.get('robot'): paquet['robot']['classement'] = classement_sans_argent(paquet.get('classement'))
    print('robot (Robot Studio) :', 'maj ' + str(paquet['robot'].get('maj')) if paquet.get('robot') else 'absent')
    brut = gzip.compress(json.dumps(paquet, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 6)
    cle = hashlib.pbkdf2_hmac('sha256', MDP.encode('utf-8'), SEL, TOURS, 32)
    iv = os.urandom(12)
    out = base64.b64encode(iv + AESGCM(cle).encrypt(iv, brut, None)).decode()
    pub = Path('pub_donnees'); pub.mkdir(exist_ok=True)
    (pub / 'dash.bin').write_text(out)
    # Robot Studio : petit paquet séparé (quelques Ko au lieu de ~11 Mo), même clé
    if not paquet.get('robot'):   # PC éteint / Drive vide : on remet l'ancien robot.bin (la branche est refaite à chaque fois)
        try:
            import urllib.request
            ancien = urllib.request.urlopen(f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', 'Jawedcyclom/clipfrfilm-live')}/donnees/robot.bin", timeout=20).read()
            (pub / 'robot.bin').write_bytes(ancien)
            print('robot.bin : pas de nouvel état, ancien fichier gardé')
        except Exception:
            print('robot.bin : pas de nouvel état ni ancien fichier')
    iv2 = os.urandom(12)
    rob = gzip.compress(json.dumps({'v': 1, 'robot': paquet.get('robot')}, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 9)
    if paquet.get('robot'): (pub / 'robot.bin').write_text(base64.b64encode(iv2 + AESGCM(cle).encrypt(iv2, rob, None)).decode())
    print(f'dashboard web : {len(out) // 1024} Ko chiffrés')
    if '--local' in sys.argv: return
    depot, jeton = os.environ.get('GITHUB_REPOSITORY'), os.environ.get('GH_TOKEN')
    cmd = ['git', '-C', str(pub)]
    for c in (['init', '-q'], ['checkout', '-q', '-B', 'donnees'], ['add', 'dash.bin', 'robot.bin'],
              ['-c', 'user.name=robot', '-c', 'user.email=robot@users.noreply.github.com', 'commit', '-qm', 'donnees chiffrées', '--allow-empty']):
        subprocess.run(cmd + c, capture_output=True)
    r = subprocess.run(cmd + ['push', '-qf', f'https://x-access-token:{jeton}@github.com/{depot}.git', 'donnees'], capture_output=True, text=True)
    if r.returncode: sys.exit('Publication chiffrée échouée')
    print('dashboard web → branche donnees', 'OK' if r.returncode == 0 else 'ÉCHEC')   # (jamais la commande : elle contient le jeton)


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.exit('dashboard web : ' + type(e).__name__)
