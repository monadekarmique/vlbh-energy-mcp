# Le savoir adressé — contrat v1 (digisha, 19.12.2026)

Cartes : 39a78383 (le circuit, note pleine), 040fd4ec (l'envoyeur local), ed1b707d (la lecture dans SVLBH 5 Elements & Hues).
Décisions de Patrick, 19.12 (fenêtre de fable, citées sur 39a78383) : le geste dans Clé Électro Mac et iPad (pas iPhone) et
sur cockpit.svlbh.com ; DiGiSha rédige, style DiGiSha orienté cercle, relu dans la conversation, « Garder » arrête la version ;
la version gardée est un savoir ADRESSÉ, lisible par la destinataire, Patrick, les ST4 et ST5 ; un texte court + le lien part
sur WhatsApp en nom de Patrick (sans « c'est Claude »), le symptôme derrière le lien ; « envoie » après le texte exact vu, ou
bouton « Envoyer à <prénom> » sous ce texte ; l'envoi est journalisé. Fenêtre digisha : « c'est mother bee android qui va
cosntruire ce programme » (l'envoyeur ; il existe déjà : pont-envois, carte 040fd4ec).

Rien de ceci n'est en ligne. Ordre : la pose (base) → le serveur → les apps. Chaque étape a son « pose oui » ou son « on pousse ».

Toutes les routes : en-têtes habituels de DiGiSha (X-VLBH-Token, Authorization: Bearer <jeton de la personne>). Les refus
sont des HTTP avec `detail` en français, lisible tel quel à l'écran.

---

## (a) Le point de situation, dans la conversation — Patrick seul

`POST /digisha/accompagnement` comme aujourd'hui, avec :

```json
{ "messages": [{"role": "user", "content": "<le symptôme, tel que Patrick le tape>"}, …],
  "fil_consultante_id": "<la fiche>",
  "a_propos": "point_de_situation",
  "canal": "z?" }
```

- DiGiSha lit la fiche (ses séances, ses décodages) et rédige le point de situation dans son style, pour le cercle.
- Les tours suivants (« enlève … », « ajoute … », « mets … avant ») réécrivent la bulle entière : la dernière réponse de
  DiGiSha est toujours la version complète, jamais un morceau.
- La conversation se range dans la fiche comme toute séance d'accompagnement.
- Refus : 403 « le point de situation est réservé à Patrick » ; 422 « point de situation : il faut une fiche
  (fil_consultante_id) » ; les autres refus de /accompagnement, inchangés.
- « Garder » (le mot tapé ou le bouton) n'est PAS envoyé à DiGiSha : l'app appelle (b) avec la dernière réponse.

## (b) Garder → le savoir adressé — Patrick seul

`POST /digisha/savoir-adresse/garder`

```json
{ "fil_consultante_id": "<la fiche = le sujet>",
  "destinataire_svlbh_id": "<une praticienne rendue par (c)>",
  "texte": "<la dernière réponse de DiGiSha, mot pour mot>",
  "bulles": [{"role": "user", "texte": "…", "heure": "08h12"}, {"role": "assistant", "texte": "…"}],
  "titre": "<facultatif ; sinon « Point de situation du jj.mm.aaaa »>",
  "app": "cle_electro_mac | cle_electro_ipad | cockpit" }
```

Réponse 200 :

```json
{ "savoir_id": "<uuid>", "lien": "<voir (f)>", "titre": "…",
  "destinataire": {"svlbh_id": "…", "prenom": "Chloé"}, "schemas": 0 }
```

- C'est une extension de `/digisha/suite/enregistrer` : même table (`digisha_suite_savoir`), stade 4 (lu par DiGiSha pour
  les ST4, ST5 et Patrick), le résumé = `texte`, les bulles = `bulles`. Les schémas synoptiques s'y ajoutent comme à tout
  savoir (points, méridiens, chaînes).
- Refus : 403 Patrick seul ; 404 « fiche inconnue » ; 422 « cette personne n'est pas une destinataire de la fiche » (hors de
  la liste (c)) ; 422 « le texte est vide » ; 502 « la base n'a pas gardé le savoir ».

## (c) Les destinataires possibles d'une fiche — Patrick seul

`GET /digisha/savoir-adresse/destinataires?fil_consultante_id=<fiche>`

```json
[ { "svlbh_id": "…", "prenom": "Chloé", "role": "référente", "stade": "ST5",
    "canal": "z1", "joignable": true, "appareil": "ios" } ]
```

- Les praticiennes liées à la fiche : référente (`referrer_svlbh_id`), accompagnante, praticienne, collaboratrices — Patrick
  lui-même exclu. Une seule ligne par personne ; l'ordre ci-dessus.
- `canal` : le pont proposé. **z1 pour une thérapeute ST3 et au-delà** (Patrick, 19.12, fenêtre digisha : « un envoie est
  déposé sur le z1 de la Théreopezte St3+ »), quel que soit le canal de sa fiche ; en dessous, celui de sa propre fiche
  (`canal_atteint`, sinon `whatsapp_bridge`, sinon `canal`), z1 à z4. Patrick peut en choisir un autre à l'envoi (e).
- `joignable` : sa propre fiche porte un numéro WhatsApp. Le numéro n'est jamais rendu à l'app.
- Liste vide : la fiche n'a personne à qui adresser (l'app le dit, sans bouton).

## (d) L'aperçu du message WhatsApp EXACT — Patrick seul

`POST /digisha/savoir-adresse/apercu` `{ "savoir_id": "…", "pont": "z3" }` (`pont` facultatif : celui de (c))

```json
{ "texte": "Chloé, mon point de situation pour Monique : <lien>",
  "pont": "z1", "cible_nom": "Chloé Gattlen Sar", "lien": "…", "joignable": true }
```

- Le texte est en nom de Patrick, sans ligne Claude, sans le symptôme : « <prénom de la destinataire>, mon point de situation
  pour <prénom de la fiche> : <lien> » (Patrick, 19.12, fenêtre digisha : « Plus court »). Patrick le voit à chaque fois et
  peut le corriger dans l'app avant d'envoyer ; c'est le texte affiché qui part, tel quel.
- Le bouton « Envoyer à <prénom> » n'apparaît que sous ce texte affiché en entier.

## (e) L'envoi et son journal — Patrick seul

`POST /digisha/savoir-adresse/envoyer` `{ "savoir_id": "…", "pont": "z3", "texte": "<le texte affiché, tel quel>" }`

```json
{ "demande_id": "<uuid>", "etat": "attente", "grace_s": 5 }
```

- Le serveur appelle, avec le jeton de Patrick, la RPC `digisha_savoir_adresse_envoyer` (propriétaire seul, SECURITY
  DEFINER) qui, en une transaction, écrit la ligne de `pont_demande` et l'entrée « envoi » du journal. La ligne :
  - `genre` = « message » (le genre existant : texte seul, aucun nouveau genre) ;
  - `pont` ∈ z1, z2, z3, z4 — z5 refusé par la RPC (z5 reste à Patrick seul) ;
  - `cible_jid` = le numéro de la destinataire, chiffres seuls, lu en base dans sa propre fiche (jamais fourni par l'app,
    jamais un @lid) ; `cible_nom` = son nom ; `texte` = le texte affiché, tel quel ;
  - `origine` = « savoir_adresse » (colonne ajoutée par la pose, nulle pour les envois du cockpit) ;
  - `demande_par` = Patrick.
- L'envoyeur local (pont-envois, launchd, MacBook Pro — carte 040fd4ec) la ramasse après 5 s, la verrouille, l'envoie, écrit
  `parti` ou `refuse`. Pour `origine` = « savoir_adresse », il refuse aussi z5 et un `cible_jid` en @lid (motif écrit), et une
  demande dont le pont reste déconnecté passe à `refuse` après 30 minutes (motif « pont zN déconnecté depuis 30 min »). Patrick
  ne veut pas qu'un message parte des heures plus tard (« non », fenêtre de mother bee android, 19.12) ; les 30 minutes sont
  la proposition retenue sauf mot contraire. Seul Patrick dépose une demande (« moi pour l'instant », même fenêtre).
- Pendant les 5 s : `POST /digisha/savoir-adresse/annuler` `{ "demande_id": "…" }` → `{ "annule": true|false }`.
- Refus : 403 Patrick seul ; 404 « savoir inconnu » ; 422 « le texte ne porte pas le lien du savoir » ; 422 « pont : z1 à
  z4 » ; 422 « la destinataire n'a pas de numéro WhatsApp » ; 409 « un envoi de ce savoir attend déjà » ; 502 « la base n'a
  pas pris la demande ».

`GET /digisha/savoir-adresse/<savoir_id>/journal` → le journal du savoir, le plus récent d'abord :

```json
[ { "quoi": "envoi", "le": "…", "par": "Patrick", "pont": "z3", "etat": "parti", "resultat": "<id du message>" },
  { "quoi": "ouvert", "le": "…", "par": "Chloé" } ]
```

`etat` : `attente` → `en_cours` → `parti` | `refuse` | `annule` (ceux de pont_demande).

## (f) Le lien et la lecture — la destinataire, Patrick, les ST4 et ST5

- Le lien : `https://priv.svlbh.com/savoir/<savoir_id>` — un lien universel. Mesuré le 19.12 vers 08:58 (mother bee priv
  apps apple) : aucun domaine n'est encore associé à l'app ; priv.svlbh.com sert déjà celui des apps Priv
  (svlbh-priv-web, src/app/.well-known/apple-app-site-association/route.ts : /invite/*, /auth/native-callback*,
  /programmes/*, /digisha/*). priv.svlbh.com est retenu (la proposition recommandée à Patrick, sans mot contraire) :
  il y faut l'appID NKJ86L447D.M100-LS100-DM85.SVLBH-FiveElementsHues avec le chemin /savoir/*, et « applinks:priv.svlbh.com »
  dans les droits de l'app.
- L'app ouvre le lien, connecte la personne, puis lit :

`GET /digisha/savoir-adresse/<savoir_id>` (jeton de la lectrice)

```json
{ "savoir_id": "…", "titre": "…", "texte": "<le point de situation, mot pour mot>", "de": "Patrick",
  "sujet": {"prenom": "Monique"}, "cree_le": "…",
  "photos": [{"url": "<lien signé 1 h>", "legende": "Schéma synoptique — points et méridiens"}] }
```

- Lisible par : la destinataire, Patrick, et toute ST4 ou ST5. Les autres : 403 « ce savoir ne t'est pas adressé ».
  Inconnu ou retiré : 404.
- La première lecture par la destinataire écrit « ouvert » au journal (une fois).

## La pose qui porte tout (à écrire par digisha, jouée à blanc, montrée, puis « pose oui »)

- `digisha_suite_savoir` : + `sujet_consultante_id uuid`, + `destinataire_svlbh_id uuid` (tous deux nuls pour une suite
  ordinaire, tous deux remplis pour un savoir adressé).
- `digisha_savoir_adresse_journal` (savoir, quoi ∈ {envoi, ouvert}, demande_id, pont, par, le) ; RLS : Patrick lit tout,
  la destinataire lit le sien.
- `pont_demande` : + `origine text` (nulle par défaut : rien ne change pour le cockpit ni pour pont_demander).
- RPC : `…_garder` et `…_envoyer` (propriétaire seul), `…_lire` (destinataire, propriétaire, ST4/ST5 ; écrit « ouvert »),
  `…_destinataires` (propriétaire seul). Retour : -RETOUR.
