"""Relevé des AUTRES comptes TikTok de Jawed (05/12/2026 : actuclip.film, clip2dz, clipactufrdrole, tous reliés à Cyclom).
Même calcul que le compte principal (live_relay : vues gagnées du jour, par heure, par vidéo), mais en UN appel yt-dlp
par compte (la liste du profil donne déjà vues / likes / commentaires / partages de chaque vidéo) : rapide, PC éteint.
Historique sur Drive : CLIP tiktok/dashboard/state/live_full_<compte>.json ; résultat : state/<compte>_live.json (lu par publier_chiffre.py)."""
import json, re, subprocess, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_relay as L, tiktok_watch as W

AUTRES = ['actuclip.film', 'clip2dz', 'clipactufrdrole']
ST = Path('state'); ST.mkdir(exist_ok=True)
L.LOG = ST / 'log_autres.txt'
REMOTE = 'gdrive:CLIP tiktok/dashboard/state'


def profil(c):
    """abonnés et likes totaux (page publique du profil)."""
    try:
        ui = W._ssr(f'https://www.tiktok.com/@{c}').get('webapp.user-detail', {}).get('userInfo', {})
        st = ui.get('statsV2') or ui.get('stats') or {}
        return (int(st['followerCount']) if st.get('followerCount') is not None else None,
                int(st['heartCount']) if st.get('heartCount') is not None else None)
    except Exception:
        return None, None


def videos(c):
    r = subprocess.run([sys.executable, '-m', 'yt_dlp', '--flat-playlist', '--playlist-end', '400', '-j',
                        f'https://www.tiktok.com/@{c}'], capture_output=True, text=True, timeout=150)
    out = []
    for l in r.stdout.splitlines():
        try: d = json.loads(l)
        except Exception: continue
        if not str(d.get('id', '')).isdigit(): continue
        out.append({'item_id': d['id'], 'play_count': int(d.get('view_count') or 0), 'like_count': int(d.get('like_count') or 0),
                    'comment_count': int(d.get('comment_count') or 0), 'share_count': int(d.get('repost_count') or 0),
                    'create_time': int(d.get('timestamp') or 0), 'desc': (d.get('description') or d.get('title') or ''),
                    'duration': int(d.get('duration') or 0) * 1000})
    return out


def un(c):
    tag = c.replace('.', '_')
    L.FULL, L.OUT = ST / f'live_full_{tag}.json', ST / f'{tag}_live.json'
    L.STUDIO = ST / f'studio_{tag}_absent.json'   # pas de TikTok Studio pour ces comptes
    subprocess.run(['rclone', 'copy', REMOTE, str(ST), '--include', L.FULL.name], capture_output=True)
    items = videos(c)
    f, h = profil(c)
    print(f'@{c} : {len(items)} vidéos lues, {f} abonnés')
    if not items:
        if L.FULL.exists() and not L.OUT.exists():   # compte sans vidéo lisible : on garde le dernier état
            L.OUT.write_text(json.dumps(L.build(json.loads(L.FULL.read_text(encoding='utf-8'))), ensure_ascii=False), encoding='utf-8')
        return
    L.ingest({'items': items, 'followers': f, 'hearts': h, 'source': 'public'})
    subprocess.run(['rclone', 'copyto', str(L.FULL), f'{REMOTE}/{L.FULL.name}'], capture_output=True)


for c in AUTRES:
    try: un(c)
    except Exception as e: print(f'@{c} :', type(e).__name__, str(e)[:200])
