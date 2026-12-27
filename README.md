# OsmAnd Map Manager

Outil Linux (Debian) qui, au branchement d’un **Fairphone 6**, propose de mettre à jour les cartes OsmAnd **déjà présentes** sur le téléphone. Ce n’est pas un clone d’OsmAnd : c’est un gestionnaire de fichiers cartographiques.

Périmètre retenu pour la v1 :

- transport **MTP** uniquement ;
- interface **PySide6** ;
- paquet OsmAnd **`net.osmand`** ;
- cartes **standard** seulement ;
- appareil **Fairphone 6** uniquement ;
- au branchement : **fenêtre et icône de notification** ;
- licence **MIT**.

Le dépôt contient le squelette, le téléchargeur HTTPS, l’adaptateur MTP, une **UI PySide6** et l’orchestration : détection, proposition, téléchargement, remplacement des cartes déjà présentes, bilan. Les tests n’appellent pas le serveur OsmAnd et n’exigent pas de téléphone. Le remplacement d’un gros `.obf` en MTP réel n’a pas encore été mesuré sur le Fairphone 6.

## Pourquoi cet outil

OsmAnd republie les cartes standard environ une fois par mois. Les mettre à jour depuis le téléphone consomme le quota de la version gratuite, la connexion mobile et du temps. L’idée : brancher le Fairphone, voir quelles cartes sont déjà là, comparer avec le catalogue, puis proposer de ne rafraîchir que celles-ci.

La page [list.php](https://download.osmand.net/list.php) est un tableau HTML destiné à un navigateur. L’application OsmAnd lit plutôt l’index XML `https://download.osmand.net/get_indexes`. Ce squelette parse cet XML, limité aux éléments `region` de `type="map"`. `list.php` n’est pas la source principale.

Les données OpenStreetMap sont sous ODbL. Les fichiers `.obf` sont publiés par OsmAnd. L’usage visé est personnel : mise à jour des cartes déjà présentes, sans miroir public ni téléchargement du monde entier.

## Architecture

Le code est organisé en couches. Le domaine ne connaît ni Qt, ni USB, ni HTTP.

```text
UI PySide6  →  application  →  domaine
                    ↑
            infrastructure (parseur XML, téléchargeur HTTPS, USB, MTP, fake téléphone)
```

- **`domain`** : normalisation des noms OsmAnd et règle de mise à jour.
- **`application`** : ports `RemoteCatalog`, `MapDownloader`, `DeviceWatcher` et `PhoneStorage`, cas d’usage « proposer les mises à jour » et « appliquer les mises à jour ».
- **`infrastructure`** : parseur `get_indexes`, téléchargeur HTTPS, détection sysfs Fairphone 6, inventaire et remplacement MTP via `gio`, et `PhoneStorage` en mémoire.
- **`ui`** : fenêtre PySide6, icône de notification, détection du Fairphone 6, liste des cartes, confirmation, progression et bilan.

### Noms de fichiers

Le catalogue publie par exemple `France_ile-de-france_europe_2.obf.zip`. OsmAnd installe en général `France_ile-de-france_europe.obf`, sans le suffixe de format `_2`. Le domaine ramène ces formes à une même clé.

Cartes observées sur le Fairphone 6 le 27 décembre 2026 : `World_basemap_mini.obf`, `France_ile-de-france_europe.obf`, `France_normandy_europe.obf`.

### Règle de mise à jour

Seules les cartes **déjà présentes** sont considérées. Une carte est proposée à la mise à jour lorsque la **taille locale** diffère du champ catalogue **`contentSize`** (taille exacte du `.obf` extrait). La date du fichier (`mtime`) seule ne suffit pas : une copie MTP peut modifier la date sans garantir que les octets correspondent à la version publiée.

### Téléchargement

Le zip est récupéré en HTTPS (`https://download.osmand.net/download?file=…`), en suivant les redirections vers le miroir. Un fichier `.part` permet la reprise `Range`. La taille du zip est comparée à `containerSize`, puis le `.obf` extrait à `contentSize`. Le fichier produit porte le nom local sans `_2`, par exemple `Andorra_europe.obf`. `Last-Modified` HTTP n’est pas utilisé comme date de carte.

### Téléphone MTP

Le Fairphone 6 est reconnu par USB `18d1:4ee1` (ou `4ee2`) **et** la chaîne produit `The Fairphone (Gen. 6)`. Le VID/PID seul ne suffit pas. L’inventaire lit `Android/data/net.osmand/files/` via `gio` / `gvfs`, à partir de l’URI MTP réellement montée, pas seulement `mtp://[usb:bus,dev]/`. `gvfs-backends` est requis. Le remplacement copie d’abord vers `nom.obf.part`, vérifie la taille, retire l’ancien fichier, puis renomme. Seules les cartes déjà présentes sont remplacées. Fermez OsmAnd avant le transfert.

## Installation et lancement

Python 3.11 ou plus récent.

```bash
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

Au lancement, l’application surveille le Fairphone 6. Au branchement, elle affiche la fenêtre, une notification, l’inventaire MTP et le plan de mise à jour. Après confirmation, elle télécharge les cartes dans `~/.cache/osmand-map-manager/maps/`, les transfère en MTP, vérifie les tailles, puis affiche le bilan.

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
