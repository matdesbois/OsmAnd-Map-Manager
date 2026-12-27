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

Le dépôt contient le squelette (domaine, ports, parseur `get_indexes`, fake téléphone, UI minimale) et le **téléchargeur HTTPS**. Les tests n’appellent pas le serveur OsmAnd. Aucune écriture réelle n’est faite sur le téléphone.

## Pourquoi cet outil

OsmAnd republie les cartes standard environ une fois par mois. Les mettre à jour depuis le téléphone consomme le quota de la version gratuite, la connexion mobile et du temps. L’idée : brancher le Fairphone, voir quelles cartes sont déjà là, comparer avec le catalogue, puis proposer de ne rafraîchir que celles-ci.

La page [list.php](https://download.osmand.net/list.php) est un tableau HTML destiné à un navigateur. L’application OsmAnd lit plutôt l’index XML `https://download.osmand.net/get_indexes`. Ce squelette parse cet XML, limité aux éléments `region` de `type="map"`. `list.php` n’est pas la source principale.

Les données OpenStreetMap sont sous ODbL. Les fichiers `.obf` sont publiés par OsmAnd. L’usage visé est personnel : mise à jour des cartes déjà présentes, sans miroir public ni téléchargement du monde entier.

## Architecture

Le code est organisé en couches. Le domaine ne connaît ni Qt, ni USB, ni HTTP.

```text
UI PySide6  →  application  →  domaine
                    ↑
            infrastructure (parseur XML, téléchargeur HTTPS, fake téléphone)
```

- **`domain`** : normalisation des noms OsmAnd et règle de mise à jour.
- **`application`** : ports `RemoteCatalog`, `MapDownloader` et `PhoneStorage`, cas d’usage « proposer les mises à jour ».
- **`infrastructure`** : parseur `get_indexes`, téléchargeur HTTPS et `PhoneStorage` en mémoire.
- **`ui`** : fenêtre PySide6 minimale qui démarre, sans détection USB réelle.

### Noms de fichiers

Le catalogue publie par exemple `France_ile-de-france_europe_2.obf.zip`. OsmAnd installe en général `France_ile-de-france_europe.obf`, sans le suffixe de format `_2`. Le domaine ramène ces formes à une même clé.

Cartes observées sur le Fairphone 6 le 27 décembre 2026 : `World_basemap_mini.obf`, `France_ile-de-france_europe.obf`, `France_normandy_europe.obf`.

### Règle de mise à jour

Seules les cartes **déjà présentes** sont considérées. Une carte est proposée à la mise à jour lorsque la **taille locale** diffère du champ catalogue **`contentSize`** (taille exacte du `.obf` extrait). La date du fichier (`mtime`) seule ne suffit pas : une copie MTP peut modifier la date sans garantir que les octets correspondent à la version publiée.

### Téléchargement

Le zip est récupéré en HTTPS (`https://download.osmand.net/download?file=…`), en suivant les redirections vers le miroir. Un fichier `.part` permet la reprise `Range`. La taille du zip est comparée à `containerSize`, puis le `.obf` extrait à `contentSize`. Le fichier produit porte le nom local sans `_2`, par exemple `Andorra_europe.obf`. `Last-Modified` HTTP n’est pas utilisé comme date de carte.

Le remplacement d’un gros `.obf` par MTP n’est pas encore testé : le transfert réel n’est pas encore implémenté.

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

La détection USB réelle n’est pas encore branchée. La fenêtre s’ouvre et indique que le squelette n’inventorie pas encore le téléphone.

Dépendances système prévues pour les étapes suivantes (pas nécessaires pour les tests de ce squelette) : `gvfs-backends` pour MTP, règles udev Android. Sur le Fairphone 6 mesuré : USB `18d1:4ee1`, `iProduct` `The Fairphone (Gen. 6)`.

## Tests

Les tests n’appellent pas `download.osmand.net`. Ils s’appuient sur une fixture XML réduite, un téléphone factice en mémoire et un serveur HTTP local qui imite redirection, zip et reprise `Range`.

```bash
pip install -e ".[dev]"
pytest
```

PySide6 n’est pas requis pour lancer `pytest` : les tests couvrent le domaine, le parseur et le téléchargeur. L’interface se lance après installation du paquet.

La CI GitHub Actions exécute la même commande `pytest`, sans réseau OsmAnd.

## Licence

MIT. Voir le fichier [LICENSE](LICENSE).
