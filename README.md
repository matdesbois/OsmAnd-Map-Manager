# OsmAnd Map Manager

Outil Linux (Debian) qui, au branchement d’un **Fairphone 6**, propose de mettre à jour les cartes OsmAnd déjà présentes et d’installer des cartes standard absentes. Ce n’est pas un clone d’OsmAnd : c’est un gestionnaire de fichiers cartographiques.

Périmètre retenu pour la v1 :

- transport **MTP** uniquement ;
- interface **PySide6** ;
- paquet OsmAnd **`net.osmand`** ;
- cartes **standard** seulement ;
- appareil **Fairphone 6** uniquement ;
- au branchement : **fenêtre et icône de notification** au logo OsmAnd ;
- licence **MIT**.

Le dépôt contient le téléchargeur HTTPS, l’adaptateur MTP, une **UI PySide6** et l’orchestration : détection, proposition de mise à jour, proposition d’installation, téléchargement, transfert, bilan. Les tests n’appellent pas le serveur OsmAnd et n’exigent pas de téléphone. Le 28 décembre 2026, la mise à jour d’une carte a fonctionné sur le Fairphone 6 de l’utilisateur. L’icône de notification reprend le symbole officiel OsmAnd (`logo/osmand/symbol_osmand.svg` dans OsmAnd-misc). OsmAnd et son logo restent la propriété de leurs auteurs.

## Pourquoi cet outil

OsmAnd republie les cartes standard environ une fois par mois. Les mettre à jour depuis le téléphone consomme le quota de la version gratuite, la connexion mobile et du temps. L’idée : brancher le Fairphone, voir quelles cartes sont déjà là, comparer avec le catalogue, proposer de rafraîchir celles-ci, et installer une carte standard encore absente si vous la sélectionnez.

La page [list.php](https://download.osmand.net/list.php) est un tableau HTML destiné à un navigateur. L’application OsmAnd lit plutôt l’index XML `https://download.osmand.net/get_indexes`. Ce squelette parse cet XML, limité aux éléments `region` de `type="map"`. `list.php` n’est pas la source principale.

Les données OpenStreetMap sont sous ODbL. Les fichiers `.obf` sont publiés par OsmAnd. L’usage visé est personnel : mise à jour et installation ciblée, sans miroir public ni téléchargement du monde entier.

## Architecture

Le code est organisé en couches. Le domaine ne connaît ni Qt, ni USB, ni HTTP.

```text
UI PySide6  →  application  →  domaine
                    ↑
            infrastructure (parseur XML, téléchargeur HTTPS, USB, MTP, fake téléphone)
```

- **`domain`** : normalisation des noms OsmAnd, règle de mise à jour, liste des cartes installables.
- **`application`** : ports `RemoteCatalog`, `MapDownloader`, `DeviceWatcher` et `PhoneStorage`, cas d’usage de proposition, de mise à jour et d’installation.
- **`infrastructure`** : parseur `get_indexes`, téléchargeur HTTPS, détection sysfs Fairphone 6, inventaire, remplacement et installation MTP via `gio`, et `PhoneStorage` en mémoire.
- **`ui`** : fenêtre PySide6, icône de notification, listes des cartes présentes et installables, confirmation, barre de progression et bilan.

### Noms de fichiers

Le catalogue publie par exemple `France_ile-de-france_europe_2.obf.zip`. OsmAnd installe en général `France_ile-de-france_europe.obf`, sans le suffixe de format `_2`. Le domaine ramène ces formes à une même clé.

Cartes observées sur le Fairphone 6 le 27 décembre 2026 : `World_basemap_mini.obf`, `France_ile-de-france_europe.obf`, `France_normandy_europe.obf`.

### Règle de mise à jour

Une carte déjà présente est proposée à la mise à jour lorsque la **taille locale** diffère du champ catalogue **`contentSize`** (taille exacte du `.obf` extrait). La date du fichier (`mtime`) seule ne suffit pas : une copie MTP peut modifier la date sans garantir que les octets correspondent à la version publiée.

Les cartes standard du catalogue **absentes** du téléphone apparaissent dans une seconde liste. Rien n’est installé sans sélection et confirmation.

### Téléchargement

Le zip est récupéré en HTTPS (`https://download.osmand.net/download?file=…`), en suivant les redirections vers le miroir. Un fichier `.part` permet la reprise `Range`. La taille du zip est comparée à `containerSize`, puis le `.obf` extrait à `contentSize`. Le fichier produit porte le nom local sans `_2`, par exemple `Andorra_europe.obf`. `Last-Modified` HTTP n’est pas utilisé comme date de carte.

### Téléphone MTP

Le Fairphone 6 est reconnu par USB `18d1:4ee1` (ou `4ee2`) **et** la chaîne produit `The Fairphone (Gen. 6)`. Le VID/PID seul ne suffit pas. L’inventaire lit `Android/data/net.osmand/files/` via `gio` / `gvfs`. Il repère le volume avec `gio mount -li`, le monte, puis relit le stockage. Si `gio list` est encore vide, il lit le dossier gvfs `/run/user/…/gvfs/mtp:host=…`. `gvfs-backends` est requis. Le remplacement ou l’installation copie d’abord vers `nom.obf.part`, vérifie la taille, puis renomme. Une mise à jour ne remplace que les cartes déjà présentes. Une installation refuse une carte déjà là. Fermez OsmAnd avant le transfert. Le 28 décembre 2026, la mise à jour a fonctionné sur le Fairphone 6.

## Installation et lancement

Python 3.11 ou plus récent.

Placez-vous dans le dossier du dépôt, pas dans `~` :

```bash
git clone https://github.com/matdesbois/OsmAnd-Map-Manager.git
cd OsmAnd-Map-Manager
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Lancer la fenêtre :

```bash
osmand-map-manager
# ou
python -m osmand_map_manager
```

Au lancement, l’application surveille le Fairphone 6. Au branchement ou au rebranchement, elle affiche la fenêtre, une notification, l’inventaire MTP, les mises à jour et les cartes installables. Si le MTP n’est pas encore prêt, elle réessaie quelques fois tant que le téléphone reste branché, puis s’arrête. Le bouton Actualiser relance la lecture. Après confirmation, une barre de progression suit le téléchargement ; le transfert MTP s’affiche en animation d’attente. Les fichiers passent par `~/.cache/osmand-map-manager/maps/`, puis sont copiés en MTP.

Pour ouvrir le programme tout seul au branchement USB, depuis le dossier du dépôt et avec le venv activé :

```bash
cd ~/OsmAnd-Map-Manager
source .venv/bin/activate
git checkout main
git pull origin main
pip install -e ".[dev]"
sh scripts/install-usb-launch.sh
```

Le script demande `sudo`, installe une règle udev, un service systemd et retient le chemin de `osmand-map-manager`. Ensuite, branchez le Fairphone 6 déverrouillé en transfert de fichiers : la fenêtre s’ouvre et reste ouverte. Si l’application tourne déjà, la même fenêtre revient au premier plan. Relancez `sh scripts/install-usb-launch.sh` après une mise à jour de ce mécanisme.

Dépendances système pour l’inventaire réel : `gvfs-backends`, règles udev Android. Sur le Fairphone 6 mesuré : USB `18d1:4ee1`, `iProduct` `The Fairphone (Gen. 6)`.

## Tests

Les tests n’appellent pas `download.osmand.net` et n’utilisent pas de téléphone réel. Ils s’appuient sur une fixture XML réduite, un téléphone factice en mémoire, un serveur HTTP local, un faux sysfs USB et un faux client `gio`.

```bash
pip install -e ".[dev]"
pytest
```

Les tests hors UI n’exigent pas PySide6. Le test de fenêtre s’exécute si PySide6 est installé. L’interface se lance après installation du paquet.

La CI GitHub Actions exécute la même commande `pytest`, sans réseau OsmAnd.

## Licence

MIT. Voir le fichier [LICENSE](LICENSE).
