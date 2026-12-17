#!/usr/bin/env node
// Les savoirs des apps, pour DiGiSha (fable, 06.11.2026 — Patrick : « je trouve que DiGiSha n'utilise pas encore assez les
// savoirs croisés de mes app » ; « oui tu construis la marque corrigé et les 5 savoirs »).
//
// Extrait TELS QUELS les huit savoirs les plus croisés des dépôts des apps (~/Developer) vers data/savoirs_apps.json :
// rien n'est recopié à la main, rien n'est réécrit. Chaque version porte le STADE à partir duquel elle se lit — Patrick,
// 06.11 : « les 3 savoirs ne se contredisent pas - ils sont le savoir au stade ST2, ST3 et ST4 ». Le stade d'une version
// est celui du canal de l'app qui la porte (table canal_app, relevée le 06.11 : Priv 1 à 5 et Priv Core en z2 → ST2 ;
// Ancrage Classique, Chroma 1, 2, 3 et 5 en z3 → ST3 ; Ancrage duale et Pro Core en z4 → ST4).
//
//   node scripts/extraire_savoirs_apps.mjs            # réécrit data/savoirs_apps.json
//   node scripts/extraire_savoirs_apps.mjs --verifier # dit seulement si le fichier diffère des sources
import { execFileSync } from 'node:child_process';
import { copyFileSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import { basename, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

// SAVOIRS_DEV et SAVOIRS_SORTIE ne servent qu'à rejouer l'extraction sur une copie modifiée d'une source (une version d'app
// pas encore publiée) sans toucher au catalogue livré.
const DEV = process.env.SAVOIRS_DEV ?? join(homedir(), 'Developer');
const SORTIE = process.env.SAVOIRS_SORTIE ?? join(dirname(fileURLToPath(import.meta.url)), '..', 'data', 'savoirs_apps.json');
const DATA = join(dirname(fileURLToPath(import.meta.url)), '..', 'data');

// ── Les sources : dépôt, chemin, app qui la montre, stade ─────────────────────────────────────────────────────────
const S = {
  roseVifa: ['SVLBH-VIFA-essentielles', 'SVLBH VIFA essentielles/Data/roseDesVentsDirs.js', 'SVLBH Priv 4 VIFA', 2],
  // 11.12.2026, Patrick : « c'est l'application VIFA qui calcule cette résultante ». L'écran de la Rose de VIFA est cette page
  // (RoseDesVentsView la charge) ; vectorMath.js, le calcul partagé du même dossier, est lu pour le témoin seulement.
  roseEcran: ['SVLBH-VIFA-essentielles', 'SVLBH VIFA essentielles/Data/rose-des-vents-v0.5.2.html',
              'SVLBH Priv 4 VIFA — écran de la Rose des Vents (la résultante)', 2],
  roseVue: ['SVLBH-VIFA-essentielles', 'SVLBH VIFA essentielles/Views/RoseDesVentsView.swift', 'SVLBH Priv 4 VIFA', 2],
  roseVecteurs: ['SVLBH-VIFA-essentielles', 'SVLBH VIFA essentielles/Data/vectorMath.js', 'SVLBH Priv 4 VIFA', 2],
  roseApres: ['svlbh-cercle-lumiere-mac', 'Sources/SVLBHCercleLumiere/Panel/Views/EtApresTab.swift',
              'Ancrage Conscience Classique · Chroma 5 (page « Et après »)', 3],
  lmascVifa: ['SVLBH-VIFA-essentielles', 'SVLBH VIFA essentielles/Data/typesDE_Lmasc.js', 'SVLBH Priv 4 VIFA', 2],
  lmascChroma2: ['vlbh-chroma2-thyro', 'App/Data/typesDE_Lmasc.json', 'VLBH Chroma 2 Thyro', 3],
  sephArbre: ['svlbh-core-android', 'src/palette-chromatique/sephirothModel.ts', 'Palette Chromatique (Priv 3 Palette et socle)', 2],
  // 15.12.2026 : la Hotline refaite (svlbh-core-android v1.95.0, 78cb612, carte 37a7222f) ne porte plus SEPH_NAMES ; la même
  // table, mot pour mot (les 10 séphiroth comparées ce jour-là), vit dans les données du Décodeur, générées du Swift.
  sephNoms: ['svlbh-core-android', 'src/decodeur/donnees.ts', 'Décodeur (socle)', 2],
  tores: ['svlbh-demandes', 'Sources/SVLBHPriv1/Models/SephiraModel.swift', 'SVLBH Priv-1 (Tores de Lumière)', 2],
  wuShen: ['svlbh-vifa-android', 'src/data/wuShen.ts', 'SVLBH Priv 4 VIFA', 2],
  dpmVifa: ['svlbh-vifa-android', 'src/data/dpm.ts', 'SVLBH Priv 4 VIFA', 2],
  dpmPro: ['svlbh-pro-core-android', 'src/dpmPattern.ts', 'SVLBH Pro Core', 4],
  dimAncrage: ['svlbh-cercle-android', 'src/data/dimensions.ts', 'Ancrage Conscience Classique', 3],
  dimModeles: ['svlbh-pro-core-android', 'src/dimensionModels.ts', 'SVLBH Pro Core', 4],
  chakrasPro: ['svlbh-pro-core-android', 'src/chakraCatalog.ts', 'SVLBH Pro Core', 4],
  // 02.12.2026 (digisha) : les portes et les branches terrestres sont descendues dans svlbh-socle (« Priv core on the shared
  // base: svlbh-socle 0.1.0 », 686ab22) — le script ne tournait plus ; les fichiers y sont identiques octet pour octet.
  portes: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHPorteEnergetique.swift', 'Portes énergétiques (socle)', 2],
  // 07.11.2026 — Patrick : « j'ai besoin que DiGiSha puisse apprendre le savoir des faces Dodécaèdre qui contient l'app
  // svlbh-pro-1 - la face 5 fenêtre 7h-9h Na Zi Fa Chén 5ème des 12 branches terrestres ». Trois niveaux, GATÉS par stade
  // (DEC Patrick 04.08.2026 : Niveau 1 = ST2 · Niveau 2 = ST3 · Niveau 3 = ST5) : le stade de la version est celui du niveau.
  dodeca: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHEarthlyBranches.swift', 'VLBH Chroma 5 Abondance (dodécaèdre)', 2],
  // 02.12.2026 (digisha) : la vue est montée dans svlbh-pro-core (SVLBHSolides, b0a73de) ; même texte, rendu public.
  dodecaVue: ['svlbh-pro-core', 'Sources/SVLBHSolides/PentagonEditorView.swift', 'VLBH Chroma 5 Abondance (dodécaèdre)', 5],
  // 07.11.2026 — Patrick : « j'ai besoin que DiGiSha puisse ouvrir la table des méridiens dans svlbh-priv-4 pour extraire
  // les informations Chong Mai », puis « pourquoi la version android ce savoir devrait être un savoir core ? non ? » : la
  // table est montée au cœur le soir même (svlbh-core v0.198.0, SVLBHMeridiens20, TE et non TH) ; on lit le cœur.
  meridiensCoeur: ['svlbh-core', 'Sources/SVLBHCore/Models/SVLBHMeridiens20.swift', 'SVLBH Priv 4 VIFA (table des méridiens, cœur)', 2],
  // 04.12.2026, Patrick : « je veux que DiGiSha connaisse les deux » — ce que l'onglet Méridiens MTC de VIFA montre en plus
  // de la table : les trois joyaux de Chong Mai (images) et le Protocole Thyroïde (panneau iPad, ST3+ dans l'app).
  // 04.12.2026, Patrick : « je veux que DiGiSha possède le savoir de svlbh.com/110hz et svlbh.com/110hz/duo ». Deux pages
  // PUBLIQUES (aucun seuil) : ST1, comme tout ce que la vitrine montre.
  hz: ['svlbh-com', 'public/110hz/index.html', 'svlbh.com/110hz (page publique)', 1],
  hzDuo: ['svlbh-com', 'public/110hz/duo/index.html', 'svlbh.com/110hz/duo (page publique, outil praticien)', 1],
  joyaux: ['SVLBH-VIFA-essentielles', 'SVLBH VIFA essentielles/Assets.xcassets', 'SVLBH Priv 4 VIFA (onglet Méridiens MTC)', 2],
  thyro: ['SVLBH-VIFA-essentielles', 'SVLBH VIFA essentielles/Views/ProtocoleThyroideView.swift',
    'SVLBH Priv 4 VIFA (onglet Méridiens MTC, panneau iPad)', 3],
  // 02.12.2026 — Patrick, à la voix digisha : « bee srotas a créé un décodeur des srotas dont le savoir doit être incorporé à
  // DiGiSha de manière empirique - ce décodeur de srotas est une page sur cockpit.svlbh.com/srotas » ; puis, à la question du
  // stade : « ST3 et plus ». Le type Biblical Dark Entity garde le seuil que le décodeur lui donne (stade_min 5).
  srotas: ['svlbh-cockpit-web', 'src/lib/srotas/decodeur-srotas-spec.json', 'Décodeur des srotas (cockpit /srotas)', 3],
  // 04.12.2026, Patrick : « j'ai besoin d'ajouter au savoir les 120 programmes négatifs de défunts dans les app disposant de
  // l'onglet Libération PN (PN = Programme Négatif) ». Le menu de l'onglet lit ce fichier du cœur (SVLBHPhaseIDatasets) ;
  // Android en embarque une copie identique (mesuré le 04.12). Apps : Priv-1, Priv 2 de-CH, Priv 1 Mac (onglet pour toutes,
  // DEC 04.11), ChronoFu (app Priv 5 Clélect ouverte) — des apps Priv, canal z2 → ST2.
  pn: ['svlbh-core', 'Sources/SVLBHCore/Resources/programme_negatif.json',
    'Onglet Libération PN (Priv-1, Priv 2 de-CH, Priv 1 Mac, ChronoFu)', 2],
  // 05.12.2026 : la définition des srotas, mot pour mot, telle que Patrick l'a écrite dans le livre (T1, « Interlude — Les six
  // racines de la méthode », troisième racine : l'Ayurvéda).
  // 06.12.2026, Patrick : « je veux ajouter le savoir de énergies parasitaires à DiGiSha ». La classification vit dans le
  // socle partagé (Provocation v4.8.0, recopiée verbatim du Cercle le 07.08) ; Priv-1 l'affiche dans l'onglet Épuisement
  // sans garde de stade (la garde de l'onglet ne porte que sur les Gu), comme ChronoFu, Clé électro et Pro 1 — app Priv,
  // canal z2 → ST2.
  parasites: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHParasiteEnergies.swift',
    'Énergies parasitaires (onglet Épuisement : Priv-1, ChronoFu, Clé électro, Pro 1)', 2],
  // 06.12.2026 : la fiche d'une génération de l'onglet Épuisement (Phases, Statut, Abuseur / Victime, ouvertures, Gu,
  // méridiens). Patrick : « ce sera lu au stade ST3 parce que DiGiSha n'est pas dispo avant ST3 ».
  epuisement: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHEpuisementSeance.swift',
    'Onglet Épuisement — fiche d\'une génération (Priv-1, ChronoFu, Clé électro, Pro 1)', 3],
  guRegistre: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHAuditEntites.swift', 'Registre des Gu (socle)', 3],
  // 06.12.2026, Patrick : « je veux que le savoir FCD - le menu adjacent des programmes négatifs soit ajouté à DiGiSha ».
  // Le menu « FCD » de l'onglet Libération PN, à côté de « Programmes Négatifs », lit ce fichier du cœur (fcdSelect).
  // 14.12.2026 : le menu a quitté l'onglet de Priv-1, Priv 2 de-CH et Priv 1 Mac le 13.12 (savoir « liberation_pn »).
  fcd: ['svlbh-core', 'Sources/SVLBHCore/Resources/fcd_select.json',
    'Menu FCD de la page Libération NP (ChronoFu ; retiré de Priv-1, Priv 2 de-CH et Priv 1 Mac le 13.12.2026)', 2],
  livreSrotas: ['svlbh-priv-web', 'src/lib/livres/tomes.ts', 'Livre T1 (priv), Interlude — Les six racines de la méthode', 1],
  // 08.12.2026, Patrick : « je veux ajouter à DigoSha le Savoir priv.svlbh.com/cle-electro Phase I et phase II - Scores de
  // lumière du Corps Astral ». La page lit guide_pages.json (copié de l'app iOS SVLBH-CleElectroEpuisement, b23b025) et, pour
  // ses menus, les datasets voisins. Les 120 PN et les 7 FCD des deux menus de la Phase I sont déjà le savoir
  // programmes_negatifs : ici, le texte des deux phases et les sessions de la Phase II. Page priv d'une app Priv → ST2.
  cleElectro: ['svlbh-priv-web', 'src/data/cle-electro/guide_pages.json', 'Clé électro (priv.svlbh.com/cle-electro)', 2],
  cleElectroS2: ['svlbh-priv-web', 'src/data/cle-electro/datasets/session_phase2_select.json',
    'Clé électro (priv.svlbh.com/cle-electro), menu « Session Phase 2 — Étapes »', 2],
  cleElectroRef: ['svlbh-priv-web', 'src/data/cle-electro/datasets/session_reference_phase2.json',
    'Clé électro (priv.svlbh.com/cle-electro), menu « Session Phase 2 — Référence »', 2],
  // 09.12.2026, Patrick : « je veux que le savoir Benshen Chrono acupuncture entre au savoir DiGiSha sur
  // cockpit.svlbh.com/benshen ». La page ne vit que dans le cockpit, réservé à Patrick : aucune app ne la porte (mesuré le
  // 09.12 dans ~/Developer). Son stade est donc celui du cockpit, ST6, tant que Patrick n'en dit pas un autre : un seul
  // nombre à changer ici, sur les quatre lignes.
  benshenPage: ['svlbh-cockpit-web', 'src/app/(app)/benshen/page.tsx', 'Benshen · Chrono-Acupuncture (cockpit /benshen)', 6],
  benshenPoint: ['svlbh-cockpit-web', 'src/lib/cercle/benshen.ts', 'Benshen · Chrono-Acupuncture (cockpit /benshen)', 6],
  benshenBazi: ['svlbh-cockpit-web', 'src/lib/cercle/bazi.ts', 'Benshen · Chrono-Acupuncture (cockpit /benshen)', 6],
  benshenBafa: ['svlbh-cockpit-web', 'src/lib/cercle/linggui-bafa.ts', 'Benshen · Chrono-Acupuncture (cockpit /benshen)', 6],
  // 10.12.2026, Patrick : « ajoute le savoir cockpit.svlbh.com/palette-de-lumiere.presentation.html à DiGiSha ». Le document du
  // cockpit qui porte ce nom est public/dettes-akakarm-docs/palette-de-lumiere-presentation.html — le seul fichier « palette
  // de lumière » du dépôt (cherché le 10.12), relié depuis la page /dettes-akakarm-articles. Posé d'abord en ST6, comme
  // Benshen, parce que la page ne vit que dans le cockpit ; 12.12.2026, Patrick : « dès ST2 et on pousse ».
  // 14.12.2026 : le cockpit a rangé ses articles AkaKarm de public/ dans contenus/ (13042f3, « the AkaKarm HTML articles pass
  // the cockpit entry guard ») ; le fichier est identique, son adresse en ligne aussi.
  paletteLumiere: ['svlbh-cockpit-web', 'contenus/dettes-akakarm-docs/palette-de-lumiere-presentation.html',
    'La Palette de Lumière — présentation (cockpit, Articles AkaKarm)', 2],
  // 14.12.2026, Patrick (fenêtre digisha) : « Est ce que SP4 Gosum est dans DiGiSha comme savoir? », puis « sur
  // cockpit.svlbh.com/dettes-akakarm-articles SP4 Gongsun et les 8 confluents » : l'article du cockpit « SP4 Gongsun et les
  // huit points confluents » (écrit le 12.12 par bee srotas), relié depuis la page Articles AkaKarm. La page ne vit que
  // dans le cockpit : ST6, comme Benshen, tant que Patrick n'en dit pas un autre (la Palette, sa voisine, est passée à ST2
  // sur son mot du 12.12).
  sp4Gongsun: ['svlbh-cockpit-web', 'contenus/dettes-akakarm-docs/sp4-gongsun-et-les-huit-points-confluents.html',
    'SP4 Gongsun et les huit points confluents (cockpit, Articles AkaKarm)', 6],
  // 14.12.2026, Patrick (fenêtre digisha) : « je veux ajouter à diGiSha  Partie I chapitre 3 du tome 5 : le sang et / ou la
  // Monade sur priv.svlbh.com/livres/t5/le-sang-ou-la-monade ». Le chapitre tel que priv le publie (tomes.ts, généré depuis
  // l'original par scripts/livres.py) ; son stade est celui que la garde du site exige pour son adresse
  // (gardes-de-lecture.ts, niveauExige) : ST1 le 14.12 — l'extraction échoue si la garde change, au lieu de la deviner.
  livreT5: ['svlbh-priv-web', 'src/lib/livres/tomes.ts', 'Livre T5 (priv.svlbh.com/livres/t5)', 1],
  livreGardes: ['svlbh-priv-web', 'src/lib/gardes-de-lecture.ts', 'priv.svlbh.com — qui lit quoi', 1],
  // 12.12.2026, Patrick : « sur cockpit.svlbh.com/soin-cabinet/vifa-entite-familiales je veux ajouter ce savoir à DiGiSha ».
  // La page est /soins-cabinet/vifa-entites-familiales (menu « Préparation Soins au Cabinet ») ; ce qu'elle montre vit dans
  // src/lib/cercle/soin-vifa-entites-familiales.ts, la page le met en forme (titres, étiquettes). Sa garde vient de la base
  // depuis le 15.10 (requireProgrammeMyShaman : le propriétaire et le programme myShaman) ; DiGiSha ne connaît que les
  // stades : ST6, comme Benshen, tant que Patrick n'en dit pas un autre.
  soinVifaEF: ['svlbh-cockpit-web', 'src/lib/cercle/soin-vifa-entites-familiales.ts',
    'Soin VIFA entités familiales (cockpit, Préparation Soins au Cabinet)', 6],
  soinVifaEFPage: ['svlbh-cockpit-web', 'src/app/(app)/soins-cabinet/vifa-entites-familiales/page.tsx',
    'Soin VIFA entités familiales (cockpit, Préparation Soins au Cabinet)', 6],
  // 10.12.2026, Patrick : DiGiSha demandait « la règle qui fait passer d'un total (52, 91, 143) à son nombre de combinaisons
  // possibles » ; sa réponse : « la réponse est dans les cartes audit des app qui permettent d'afficher le nombre cible et qui
  // calculent le nombre de combinaisons possible pour créer ce nombre ». Le calcul est la fonction sousEnsembles de
  // l'inspecteur des cartes d'audit (socle), montée dans Priv 2 de-CH (z2), Patrick Bays Programmes suivis et Ancrage
  // Conscience Classique (z3), Désancrage (z4) — mesuré le 10.12 ; pas sur Android. La plus basse est en z2 → ST2.
  gemaAudit: ['svlbh-socle', 'Sources/SVLBHSocle/UI/AuditEntites/AuditInspectors.swift',
    'Cartes d\'audit (Audit Entités) — alphabet sacré, champ « Nombre visé »', 2],
  gemaAlphabets: ['svlbh-socle', 'Sources/SVLBHSocle/Resources/sacred-scripts.json',
    'Cartes d\'audit (Audit Entités) — les cinq alphabets sacrés', 2],
  // 11.12.2026, Patrick (message à la voix digisha, lu à 12h08) : « savoir DiGisha, dans audit - les teintes de Couleur de
  // l'Âme - le HSV d'une teinte de couleur de l'Âme donne le Hue donc l'Azimute. » La feuille « Teinte de Couleur de l'Âme »
  // est celle de la clé chromatique d'une carte d'audit (socle) ; ses lectures (azimut, quadrant, pureté, taux de lumière)
  // sont calculées par le modèle du socle. Mêmes apps que la gématrie des cartes d'audit (mesuré le 10.12) : ST2.
  teinteFeuille: ['svlbh-socle', 'Sources/SVLBHSocle/UI/AuditEntites/AuditSheets.swift',
    'Cartes d\'audit (Audit Entités) — feuille « Teinte de Couleur de l\'Âme »', 2],
  teinteModele: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHChromatique.swift',
    'Cartes d\'audit (Audit Entités) — les lectures de la clé, calculées par le modèle du socle', 2],
  // lus pour le calcul seulement : les paires ordonnées de la grille et la lecture d'un HEX en octets
  teinteVoie: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHVoie.swift', 'Grille de la clé (socle)', 2],
  teinteHex: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHOKHSL.swift', 'Lecture d\'un HEX (socle)', 2],
  // 13.12.2026, Patrick (fenêtre digisha) : « j'aimerais ajouter le savoir Tecar à DiGiSha ». Le savoir TECAR est la fenêtre
  // TECAR de la Clé électro Mac (menu Outils), construite le 13.12 sur ses mots (svlbh-cleelectro-ios, huit commits de 14h25
  // à 15h23) ; le cours e-Learning de pwa.app.svlbh.com en reprend les textes. La Clé électro s'ouvre à partir de ST4
  // (CleElectroApp.swift ; Patrick, 19.11.2026 : « App életro épuisement depuis ST4 ») → ST4.
  tecarVue: ['svlbh-cleelectro-ios', 'CleElectroApp/Tecar/TecarVue.swift', 'Clé électro Mac — fenêtre TECAR (Outils)', 4],
  tecarAbdomen: ['svlbh-cleelectro-ios', 'CleElectroApp/Tecar/AbdomenBobines.swift',
    'Clé électro Mac — fenêtre TECAR, zone « Abdomen 3D · bobines »', 4],
  // 14.12.2026, Patrick (fenêtre digisha) : « je veux que le savoir de la fenêtre épuisement / énergies parasitaire y compris
  // les Generations soit ajouté à DiGiSha ». La fenêtre « Énergies parasites qui m'épuisent » est l'outil « Épuisement » de la
  // colonne de droite de la Clé électro Mac (carte 98b90b5a, 03.12) : l'écran Épuisement de l'iPhone porté sur Mac. Le savoir
  // du 06.12 portait déjà les énergies (ST2) et la fiche d'une génération (ST3). S'y ajoutent :
  // · les 8 pierres de la séance et leurs fiches d'enseignement (socle), que montre aussi l'onglet Épuisement de Priv-1 —
  //   même règle que la fiche d'une génération (Patrick, 06.12 : « ce sera lu au stade ST3 ») → ST3 ;
  // · la fenêtre elle-même : ses parties, la suite des générations G1, G2…, le Fork galactique, les soins enregistrés —
  //   la Clé électro s'ouvre à partir de ST4 (Patrick, 19.11.2026 : « App életro épuisement depuis ST4 ») → ST4.
  pierres: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHAuditEntites.swift',
    'Pierres de la séance Épuisement (onglet Épuisement de Priv-1, fenêtre Épuisement de la Clé électro Mac)', 3],
  pierresFiches: ['svlbh-socle', 'Sources/SVLBHSocle/Models/SVLBHPierreEnseignement.swift',
    'Pierres de la séance Épuisement — fiches d\'enseignement', 3],
  epuisementVue: ['svlbh-cleelectro-ios', 'CleElectroApp/Epuisement/EpuisementVueMac.swift',
    'Clé électro Mac — fenêtre « Énergies parasites qui m\'épuisent » (outil Épuisement)', 4],
  // lus pour la fenêtre : la séance (générations, méridien dominant, enregistrement) et la règle « génération remplie »
  epuisementSeance: ['svlbh-cleelectro-ios', 'CleElectroApp/Epuisement/EpuisementSeanceMac.swift',
    'Clé électro Mac — la séance Épuisement', 4],
  epuisementPayload: ['svlbh-cleelectro-ios', 'CleElectroApp/Epuisement/EpuisementPayloadComplet.swift',
    'Clé électro Mac — le soin Épuisement enregistré', 4],
  // 14.12.2026, Patrick (fenêtre digisha) : « ajouter le savoir Enepar à DiGiSha que nous allons affiner ». « EnePar » est
  // le bouton sous la saisie de DiGiSha, après « Clé » (socle 0.2.42 puis 0.2.44, carte 990fb745) : les énergies
  // parasitaires de mes soins Épuisement, et la ligne ⟦EnePar : …⟧ qui part avec le message. Seule la Clé électro lui
  // donne mes soins, et elle s'ouvre à partir de ST4 (Patrick, 19.11.2026 : « App életro épuisement depuis ST4 ») → ST4.
  enepar: ['svlbh-socle', 'Sources/SVLBHSocle/UI/DiGiSha/SVLBHDiGiShaEnePar.swift',
    'DiGiSha — le bouton « EnePar » sous la saisie (Clé électro)', 4],
  // lus pour EnePar : l'exemple (le soin de référence des tests du socle), la place du bouton, le bandeau de la reprise,
  // et ce que la Clé électro lit en base
  eneparTests: ['svlbh-socle', 'Tests/SVLBHSocleTests/DiGiShaEneParTests.swift', 'DiGiSha — EnePar, tests du socle', 4],
  eneparVue: ['svlbh-socle', 'Sources/SVLBHSocle/UI/DiGiSha/SVLBHDiGiShaVue.swift', 'DiGiSha — l\'écran', 4],
  eneparReprise: ['svlbh-socle', 'Sources/SVLBHSocle/UI/DiGiSha/SVLBHDiGiShaReprise.swift', 'DiGiSha — la reprise d\'un soin', 4],
  eneparCle: ['svlbh-cleelectro-ios', 'CleElectroApp/DiGiSha/DiGiShaCleElectro.swift', 'Clé électro — DiGiSha et ses lectures', 4],
  // 14.12.2026, Patrick (carte 9f3f3fc5) : « pour le programme négatif niveau 2 - je peux avoir soit un programme négatifs 02
  // avec liste déroulante comme ici soi un dodécaèdre soit un icosaèdre », puis « c'est l'app svlbh-priv-2 ». L'écran de
  // l'onglet Libération PN (trois niveaux, la forme du niveau 2, la phrase du fond), lu dans le code de svlbh-demandes, et ce
  // qu'Android et ChronoFu en ont. Onglet pour toutes (DEC 04.11), apps Priv → ST2, comme les 120 PN qu'il lit.
  libPN: ['svlbh-demandes', 'Sources/SVLBHPriv1/Views/LiberationNPDeChView.swift',
    'Onglet Libération PN (Priv 2 de-CH ; même vue dans Priv-1 et Priv 1 Mac)', 2],
  libPNOnglets: ['svlbh-demandes', 'Sources/SVLBHPriv1/Views/MainTabView.swift', 'Onglet Libération PN — qui le voit', 2],
  libPNAndroid: ['svlbh-priv1-android', 'src/lib/niveauDeuxPN.ts', 'Priv-1 Android — onglet Libération PN, niveau 2', 2],
  libPNAndroidOnglet: ['svlbh-priv1-android', 'src/screens/LiberationNPOnglet.tsx', 'Priv-1 Android — onglet Libération PN', 2],
  libPNChronoFu: ['ChronoFu', 'ChronoFu/Views/Portage/LiberationNPDeChView.swift', 'ChronoFu — page Libération NP', 2],
};

const chemin = (k) => join(DEV, S[k][0], S[k][1]);
const lire = (k) => readFileSync(chemin(k), 'utf8');
function commit(k) {
  try {
    return execFileSync('git', ['-C', join(DEV, S[k][0]), 'log', '-1', '--format=%h %cs', '--', S[k][1]], { encoding: 'utf8' }).trim();
  } catch { return ''; }
}
const version = (k, nom, entrees) => ({
  stade: S[k][3], app: S[k][2], nom, source: `${S[k][0]}/${S[k][1]}`, commit: commit(k), entrees,
});

// Un module JS/TS se lit par Node depuis une copie (les types TypeScript sont retirés par Node lui-même).
const COPIES = mkdtempSync(join(tmpdir(), 'savoirs-'));
async function module_(...cles) {
  for (const k of cles) copyFileSync(chemin(k), join(COPIES, basename(S[k][1])));
  return import(join(COPIES, basename(S[cles[0]][1])));
}

// ── Swift : les appels Type(clé: valeur, …) d'un tableau, valeurs littérales seulement ────────────────────────────
function chaineSwift(s) {
  return s.replace(/\\u\{([0-9a-fA-F]+)\}/g, (_, h) => String.fromCodePoint(parseInt(h, 16)))
          .replace(/\\"/g, '"').replace(/\\n/g, '\n').replace(/\\\\/g, '\\');
}
function appelsSwift(texte, type, debut = 0, fin = texte.length) {
  const zone = texte.slice(debut, fin), sortie = [];
  const re = new RegExp(`(?:\\b${type}|\\.init)\\(`, 'g');
  let m;
  while ((m = re.exec(zone))) {
    let i = m.index + m[0].length, prof = 1, dans = false;
    const d = i;
    for (; i < zone.length && prof > 0; i++) {
      const c = zone[i];
      if (dans) { if (c === '\\') i++; else if (c === '"') dans = false; continue; }
      if (c === '"') dans = true; else if (c === '(') prof++; else if (c === ')') prof--;
    }
    const args = zone.slice(d, i - 1), obj = {};
    const reArg = /(\w+)\s*:\s*("(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?|true|false|nil)/g;
    let a;
    // seulement les arguments de premier niveau : on retire les appels imbriqués (Color(hex: …)) avant de lire
    const plat = args.replace(/\w+\((?:[^()"]|"(?:[^"\\]|\\.)*")*\)/g, 'X');
    while ((a = reArg.exec(plat))) {
      const v = a[2];
      obj[a[1]] = v.startsWith('"') ? chaineSwift(v.slice(1, -1)) : v === 'true' ? true : v === 'false' ? false
        : v === 'nil' ? null : Number(v);
    }
    // les hex de Color(hex: "…") sont gardés sous le nom de l'argument
    const reCouleur = /(\w+)\s*:\s*Color\(hex:\s*"([^"]+)"\)/g;
    let c2;
    while ((c2 = reCouleur.exec(args))) if (!(c2[1] in obj)) obj[c2[1]] = c2[2];
    if (Object.keys(obj).length) sortie.push(obj);
    re.lastIndex = i;
  }
  return sortie;
}
function tableauSwift(texte, nom, type) {
  const d = texte.search(new RegExp(`\\b(?:let|var)\\s+${nom}\\s*:`));
  if (d < 0) throw new Error(`tableau Swift introuvable : ${nom}`);
  const ouvre = texte.indexOf('[', texte.indexOf('=', d));
  let i = ouvre + 1, prof = 1, dans = false;
  for (; i < texte.length && prof > 0; i++) {
    const c = texte[i];
    if (dans) { if (c === '\\') i++; else if (c === '"') dans = false; continue; }
    if (c === '"') dans = true; else if (c === '[') prof++; else if (c === ']') prof--;
  }
  return appelsSwift(texte, type, ouvre, i);
}

// ── Les cinq savoirs ──────────────────────────────────────────────────────────────────────────────────────────────
async function rose() {
  const { DIRS } = await module_('roseVifa');
  const apres = tableauSwift(lire('roseApres'), 'roseDirections', 'RoseDirection');
  const resultante = await roseResultante(DIRS);
  return {
    titre: 'Rose des Vents du Hara',
    description: 'Directions de la Rose des Vents : azimut, plan anatomique, associations (karmique, transgénérationnel, '
      + 'multiverses, famille, monde extérieur…) et points d\'acupression ; la résultante vectorielle calculée par VIFA (des '
      + 'azimuts, une intensité chacun, l\'élimination successive, la direction la plus proche, ses points porteurs, les '
      + 'méridiens de nuit — vaisseaux extraordinaires) ; puis élément, saison, organe et thème de chaque direction.',
    versions: [
      version('roseVifa', '16 directions · plan transverse, associations et points', DIRS.map((d) => ({ cle: d.label, ...d }))),
      version('roseEcran', 'La résultante vectorielle · azimuts, intensités, élimination successive, points porteurs, '
        + 'méridiens de nuit', resultante),
      version('roseApres', '12 directions · élément, saison, organe, thème', apres.map(({ id, colorId, ...d }) => ({ cle: d.abbr, ...d }))),
    ],
  };
}

// ── Rose des Vents : la résultante vectorielle, calculée par VIFA (11.12.2026) ────────────────────────────────────────
// Patrick, 11.12.2026, deux messages à la voix digisha (le premier lu à 13h07) ; ses mots ne vivent dans aucune app, ils
// sont écrits ici tels quels. L'écran de la Rose de VIFA (rose-des-vents-v0.5.2.html, chargé par RoseDesVentsView) porte
// son propre calcul : ses déclarations (DIRS, MTC) et ses fonctions (toVec, adiff, comb2, succElim, closestD, compute, les
// puces des méridiens de nuit) tournent ici telles quelles dans une machine virtuelle de Node, sur un document factice
// dont on relit ce que l'écran afficherait.
const MOTS_ROSE_11_12 = [
  '« le savoir de la rose des vents n\'est pas encore dans DiGiSha , si je choisis deux azimute (disons 45°et 315°) , '
    + 'j\'attribue deux intensité, (disons 25 à 45°  et 40 à 315°) - je peux alors calculer la résultante  et sur cette '
    + 'résultante , je peux activer les points d\'acupressure porteurs coréens dans ces cas EX-B28 Oejeongcheon , sur la '
    + 'résultante cectorielle calculée, je peux ajouter les méridiens de nuit - vaisseaux axtraordinaires par radiesthésie »',
  '« c\'est l\'application VIFA qui calcule cette résultante »',
];
async function roseResultante(DIRS) {
  const quoi = 'résultante de la Rose des Vents (VIFA)';
  const h = lire('roseEcran');
  const exige = (code, ou, textes) => {
    for (const t of textes) if (!code.includes(t)) throw new Error(`${quoi} : ${ou} ne dit plus « ${t} »`);
  };
  exige(lire('roseVue'), 'la vue de la Rose', ['Bundle.main.url(forResource: "rose-des-vents-v0.5.2", withExtension: "html")']);
  // le titre du panneau tel que l'écran lu le dit : VIFA 31f3cf5 (12.12.2026, carte b59b12e7) l'accentue, les apps sur
  // un écran plus ancien disent encore « Resultante » ; ni l'un ni l'autre → le témoin s'arrête sur « Resultante »
  const panneau = h.includes('Résultante vectorielle') ? 'Résultante vectorielle' : 'Resultante vectorielle';
  exige(h, 'l\'écran de la Rose', ['<div class="int-label">Intensité</div>', 'min="0" max="99999" step="1"',
    'let v=parseInt(document.getElementById(\'int-inp\').value)||0;', 'if(v<0)v=0;if(v>99999)v=99999;', 'result=null;draw();',
    'if(type===\'active\'&&activeMonades.length>=15) return;', 'if(type===\'passive\'&&passiveMonades.length>=125) return;',
    '◎ Calculer résultante', panneau, '✕ Supprimer', '↗ Exporter', 'attachedMeridians: resultAttachedMeridians',
    '🌙 Méridiens de nuit · Vaisseaux extraordinaires', '<div class="ph">Élimination successive</div>',
    'Points d\'acupressure porteurs', 'Direction alignée — aucun point perturbé', 'steps.push({vA,vB,res,df,isOpp:df>100});',
    'function clearResult(){\n  result=null;resultAttachedMeridians=[];', 'const MTC_NUIT=MTC.slice(12);']);
  // Patrick, 04.11.2026, lu dans le code de l'écran (l'avis quand rien n'est calculé)
  const mots0411 = h.match(/Patrick 04\.11\.2026 : (« calculer la résultante ne fonctionne pas pourquoi \? »)/)?.[1];
  if (!mots0411) throw new Error(`${quoi} : les mots de Patrick du 04.11 introuvables`);
  // les morceaux des mots du 11.12 cités plus bas : tirés de la phrase entière, jamais retapés
  const morceau = (debut, fin) => {
    const t = MOTS_ROSE_11_12[0], i = t.indexOf(debut), j = i < 0 ? -1 : t.indexOf(fin, i);
    if (j < 0) throw new Error(`${quoi} : morceau introuvable dans les mots du 11.12 (${debut})`);
    return `« ${t.slice(i, j + fin.length)} »`;
  };
  const motsPoints = morceau('sur cette résultante ,', 'EX-B28 Oejeongcheon');
  const motsNuit = morceau('je peux ajouter les méridiens de nuit', 'par radiesthésie');

  // ── le code de l'écran, tel quel, sur un document factice ──
  const entre = (debut, fin, inclus = false) => {
    const i = h.indexOf(debut), j = i < 0 ? -1 : h.indexOf(fin, i + debut.length);
    if (j < 0) throw new Error(`${quoi} : bloc introuvable (${i < 0 ? debut : fin})`);
    return h.slice(i, inclus ? j + fin.length : j);
  };
  const code = [entre('const DIRS=[', 'let mtcColors=MTC.map(m=>m.color);', true), entre('function toVec(', '/* ═══ MTC ═══'),
    entre('const MTC_JOUR=', 'const MTC_NUIT=MTC.slice(12);', true)].join('\n');
  const harnais = `
let activeMonades=[],passiveMonades=[],result=null,resultAttachedMeridians=[];
function draw(){}
const __el={};
var document={getElementById:(id)=>__el[id]||(__el[id]={id,textContent:'',innerHTML:'',style:{display:''}})};
globalThis.essai=(monades,nuit)=>{
  for(const k in __el)delete __el[k];
  activeMonades=monades.map((m,i)=>({id:i+1,dirIdx:m.dir===null?null:DIRS.findIndex(d=>d.label===m.dir),intensity:m.i,
    color:'#BD3482',attachedPts:[]}));
  resultAttachedMeridians=[];compute();
  for(const a of nuit||[])toggleNuitMeridian(a);
  const g=(id)=>__el[id]||{textContent:'',innerHTML:'',style:{}};
  return {panneau:g('rpnl').style.display==='block',azimut:g('rv').textContent,intensite:g('rm').textContent,
    direction:g('rd').innerHTML,avis:g('avis-resultante').textContent,etapes:g('slist').innerHTML,nuit:g('nuit-chips').innerHTML,
    attaches:[...resultAttachedMeridians],brut:result&&result.resultant};
};
globalThis.ecran={DIRS,MTC_NUIT};`;
  const ctx = vm.createContext({});
  vm.runInContext(code + harnais, ctx);
  const texte = (s) => String(s).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
  const essai = (monades, nuit = []) => {
    const r = ctx.essai(monades, nuit);
    return { ...r, direction: texte(r.direction), nuit: texte(r.nuit),
      etapes: r.etapes.split('<div class="sc"').slice(1).map((b) => {
        const [tete, paire, donne] = `<div${b}`.split('</div>').map(texte).filter(Boolean);
        return `${tete} — ${paire} ${donne}`;
      }) };
  };

  // ── témoin : l'écran et le fichier de données de VIFA disent les mêmes 16 directions (l'écran écrit sans accents) ──
  const plat = (s) => String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s*♂/g, '').replace(/↔/g, '/');
  const ed = ctx.ecran.DIRS;
  if (ed.length !== DIRS.length) throw new Error(`${quoi} : l'écran n'a plus ${DIRS.length} directions`);
  ed.forEach((d, i) => {
    const o = DIRS[i];
    if (d.label !== o.label || d.deg !== o.deg || d.plan !== o.plan || d.cardinal !== o.cardinal
      || JSON.stringify(d.pts) !== JSON.stringify(o.pts) || plat(d.assoc) !== plat(o.assoc)) {
      throw new Error(`${quoi} : la direction ${d.label} de l'écran diffère de roseDesVentsDirs.js`);
    }
  });
  const parLabel = Object.fromEntries(DIRS.map((d) => [d.label, d]));

  // ── témoin : la résultante de l'écran = la somme des vecteurs, quel que soit l'ordre des étapes ; vectorMath.js pareil ──
  const somme = (ms) => {
    let x = 0, y = 0;
    for (const m of ms) { const r = parLabel[m.dir].deg * Math.PI / 180; x += m.i * Math.sin(r); y += m.i * Math.cos(r); }
    const magnitude = Math.hypot(x, y);
    return { x, y, magnitude, bearing: magnitude > 0.001 ? (Math.atan2(x, y) * 180 / Math.PI + 360) % 360 : 0 };
  };
  const vec = (r) => [r.magnitude * Math.sin(r.bearing * Math.PI / 180), r.magnitude * Math.cos(r.bearing * Math.PI / 180)];
  const ecart = (a, b) => { const [p, q] = [vec(a), vec(b)]; return Math.hypot(p[0] - q[0], p[1] - q[1]); };
  const { succElim } = await module_('roseVecteurs', 'roseVifa');
  let graine = 1211, pire = 0, tirages = 0;
  const hasard = () => {
    graine = (graine + 0x6D2B79F5) | 0;
    let t = Math.imul(graine ^ (graine >>> 15), 1 | graine);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  for (; tirages < 300; tirages++) {
    const ms = Array.from({ length: 2 + Math.floor(hasard() * 6) },
      () => ({ dir: DIRS[Math.floor(hasard() * 16)].label, i: 1 + Math.floor(hasard() * 100) }));
    const e = ctx.essai(ms).brut;
    const p = succElim(ms.map((m, j) => ({ label: `A${j + 1}`, bearing: parLabel[m.dir].deg, intensity: m.i }))).resultant;
    pire = Math.max(pire, ecart(e, somme(ms)), ecart(e, p));
  }
  if (pire > 1e-6) throw new Error(`${quoi} : la résultante de l'écran s'écarte de la somme des vecteurs (${pire})`);

  // ── les cas montrés : l'exemple de Patrick, trois monades, deux égales et opposées, une seule, les avis ──
  const pat = [{ dir: 'NE', i: 25 }, { dir: 'NO', i: 40 }], tri = [...pat, { dir: 'S', i: 20 }];
  const opp = [{ dir: 'E', i: 30 }, { dir: 'O', i: 30 }], une = [{ dir: 'SO', i: 12 }];
  const P = essai(pat, ['Chg', 'YiQ']), T = essai(tri), O = essai(opp), U = essai(une);
  if (P.azimut !== '347.0°' || P.intensite !== '47' || P.direction !== '≈ NNO 337.5° · Transverse'
    || P.etapes.join(' | ') !== 'Étape 1 · 90° · ⊕ Composition — A1 25 ⊕ A2 40 → 47 @ 347.0°'
    || P.nuit !== 'Ren Du Chg ✓ Dai YiW YaW YiQ ✓ YaQ') {
    throw new Error(`${quoi} : l'exemple de Patrick ne rend plus « 347.0° · 47 · ≈ NNO 337.5° » (${JSON.stringify(P)})`);
  }
  if (!T.panneau || T.etapes.length !== 2 || !T.etapes[0].includes('↯ Élimination') || O.panneau || O.etapes.length !== 1
    || !U.panneau || U.etapes.length) throw new Error(`${quoi} : les cas à trois, opposés ou à une monade ont changé`);
  const avis = [essai([]), essai([{ dir: null, i: 0 }]), essai([{ dir: 'NE', i: 0 }]), essai([{ dir: 'NE', i: 0 }, { dir: 'NO', i: 0 }]),
    essai([{ dir: 'NE', i: 25 }, { dir: 'NO', i: 0 }]), essai([{ dir: 'NE', i: 25 }, { dir: 'NO', i: 0 }, { dir: 'S', i: 0 }])]
    .map((r) => r.avis);
  if (avis.some((a) => !a)) throw new Error(`${quoi} : un avis de l'écran est vide`);
  const nuitEcran = ctx.ecran.MTC_NUIT;
  if (nuitEcran.length !== 8) throw new Error(`${quoi} : l'écran n'a plus 8 méridiens de nuit`);

  const fr1 = (x) => x.toFixed(1).replace('.', ','), fr2 = (x) => x.toFixed(2).replace('.', ',').replace('-', '−');
  const monade = (m, j) => {
    const d = parLabel[m.dir];
    return `A${j + 1} : ${d.label} ${d.deg}°${d.plan ? ` · ${d.plan}` : ''}, intensité ${m.i}`;
  };
  const ecranDe = (r) => [`« ${r.azimut} »`, `intensité « ${r.intensite} »`, `« ${r.direction} »`];
  const sp = somme(pat), dp = parLabel[P.direction.match(/^≈ (\S+) /)[1]];
  const sansPoint = DIRS.filter((d) => !d.pts.length).map((d) => d.label);
  const parPoint = {};
  for (const d of DIRS) for (const p of d.pts) (parPoint[p] ||= []).push(`${d.label} ${d.deg}°`);
  const abbrs = nuitEcran.map((m) => m.abbr).join(', ');

  return [
    {
      cle: 'Résultante vectorielle de la Rose des Vents — des azimuts, une intensité chacun, puis ses points porteurs et les '
        + 'méridiens de nuit (VIFA)',
      genre: 'règle de l\'app',
      les_mots_de_patrick_11_12: MOTS_ROSE_11_12,
      ou: 'SVLBH Priv 4 VIFA, Rose des Vents. Une monade active est une flèche : sa direction parmi les 16 (le champ « Direction » '
        + 'accepte « NNO, 337.5°, endométriose… ») et son « Intensité », un nombre entier de 0 à 99 999 ; jusqu\'à 15 monades '
        + 'actives et 125 passives. « ◎ Calculer résultante » calcule ; une intensité changée retire la flèche de la résultante '
        + 'du dessin : on relance le calcul.',
      calcul: [
        'Chaque monade active qui a une direction et une intensité devient un vecteur : l\'azimut de sa direction (0° au Nord, '
          + 'sens horaire) et son intensité.',
        'Élimination successive : VIFA additionne d\'abord les deux vecteurs les plus opposés (le plus grand écart d\'angle), '
          + 'puis recommence avec ce résultat (R1, R2…) et ceux qui restent, jusqu\'au dernier : la résultante. Une étape '
          + 's\'affiche « ↯ Élimination » quand l\'écart dépasse 100°, sinon « ⊕ Composition ».',
        `La résultante est la somme des vecteurs ; l'ordre des étapes ne la change pas (vérifié sur ${tirages} tirages par les `
          + 'fonctions de VIFA) : x = Σ intensité × sin(azimut), y = Σ intensité × cos(azimut) ; azimut = atan2(x, y), ramené '
          + 'entre 0° et 360° ; intensité = √(x² + y²).',
        `Le panneau « ${panneau} » affiche l'azimut au dixième de degré,`
          + ' l\'intensité arrondie à l\'unité, et « ≈ » '
          + 'la plus proche des 16 directions avec son plan et son association ; dessous, « 🌙 Méridiens de nuit · Vaisseaux '
          + 'extraordinaires ».',
      ],
      exemple_de_patrick: `${pat.map(monade).join(' ; ')} → ${ecranDe(P).join(' · ')} (entrée « Résultante — l'exemple de Patrick »).`,
    },
    {
      cle: 'Résultante — l\'exemple de Patrick : 45° à 25 et 315° à 40',
      genre: 'exemple calculé par les fonctions de l\'app',
      monades: pat.map(monade),
      etapes: P.etapes,
      ecran: ecranDe(P),
      calcul: `x = ${pat.map((m) => `${m.i} × sin ${parLabel[m.dir].deg}°`).join(' + ')} = ${fr2(sp.x)} ; y = `
        + `${pat.map((m) => `${m.i} × cos ${parLabel[m.dir].deg}°`).join(' + ')} = ${fr2(sp.y)} ; azimut = atan2(x, y) = `
        + `${fr1(sp.bearing)}° ; intensité = √(x² + y²) = ${fr2(sp.magnitude)}`,
      direction_la_plus_proche: `${dp.label} ${dp.deg}° · ${dp.plan} — ${dp.assoc} (savoir rose_des_vents, Priv 4 VIFA)`,
      points_porteurs_de_cette_direction: dp.pts,
      les_points_dans_les_mots_de_patrick: motsPoints,
      meridiens_de_nuit: `les 8 puces du panneau de la résultante (${abbrs}) ; Patrick : ${motsNuit}`,
    },
    {
      cle: 'Résultante — l\'élimination successive, étape par étape',
      genre: 'règle de l\'app',
      regle: [
        'Le panneau « Élimination successive » montre chaque étape : « Étape n · écart° · ↯ Élimination » (écart plus grand '
          + 'que 100°) ou « ⊕ Composition », les deux vecteurs pris (A1, A2… les monades ; R1, R2… les résultats '
          + 'intermédiaires) avec leur intensité, et ce qu\'ils donnent : « → intensité @ azimut ».',
        'À chaque étape la paire prise est la plus opposée ; ensuite, ce qui reste est rangé de la plus forte intensité à la '
          + 'plus faible.',
        'Un résultat d\'intensité nulle (0,01 ou moins : deux vecteurs égaux et opposés) disparaît ; s\'il ne reste rien, le '
          + 'panneau de la résultante ne s\'ouvre pas.',
      ],
      exemple_a_trois_monades: { monades: tri.map(monade), etapes: T.etapes, ecran: ecranDe(T) },
      deux_monades_egales_et_opposees: { monades: opp.map(monade), etapes: O.etapes,
        ecran: 'aucun panneau de résultante : elles s\'annulent' },
    },
    {
      cle: 'Résultante — ce que le calcul prend et ce qu\'il laisse : monades sans intensité, monades passives',
      genre: 'texte de l\'app',
      regle: [
        'Entrent dans le calcul les monades actives qui ont une direction et une intensité plus grande que 0 ; les monades '
          + 'passives (sans intensité) n\'y entrent pas.',
        `Une seule monade : la résultante est elle-même (${monade(une[0], 0)} → ${ecranDe(U).join(' · ')}).`,
      ],
      les_mots_de_patrick_04_11: mots0411,
      avis_de_l_ecran: avis.map((a) => `« ${a} »`),
    },
    {
      cle: 'Résultante — méridiens de nuit · vaisseaux extraordinaires : les 8 puces de VIFA',
      genre: 'texte de l\'app',
      titre_a_l_ecran: '🌙 Méridiens de nuit · Vaisseaux extraordinaires',
      vaisseaux: nuitEcran.map((m) => `${m.abbr} — ${m.fr.includes(m.zh) ? m.fr : `${m.fr} ${m.zh}`}`),
      regle: [
        'Les 8 puces sont sur le panneau de la résultante, une fois calculée. Une puce touchée s\'attache à la résultante : '
          + 'elle prend « ✓ », et un point de sa couleur, à son nom, se pose au bout de la flèche ; touchée encore, elle se retire.',
        `Exemple : Chg et YiQ touchées → « ${P.nuit} ».`,
        '« ✕ Supprimer » efface la résultante et ses méridiens ; « ↗ Exporter » emporte la résultante avec ses méridiens attachés.',
      ],
      les_mots_de_patrick_11_12: motsNuit,
    },
    {
      cle: 'Résultante — les points d\'acupressure porteurs de la Rose : EX-B6 Youi, EX-B7 Yoan, EX-B28 Oejeongcheon',
      genre: 'règle de l\'app',
      dans_vifa: [
        '« Points d\'acupressure porteurs » : chaque direction porte ses points (code et nom) ; sur une monade, ses puces '
          + 's\'attachent d\'un toucher, et « ↗ Exporter » les emporte avec la monade.',
        `${sansPoint.join(', ')} n'en portent pas : « Direction alignée — aucun point perturbé ».`,
        'Le panneau de la résultante donne sa direction la plus proche, son plan et son association.',
      ],
      par_point: Object.fromEntries(Object.entries(parPoint).map(([p, ds]) => [p, ds.join(', ')])),
      les_mots_de_patrick_11_12: motsPoints,
    },
  ];
}

async function lmasc() {
  const { ALL_TYPES_DE_LMASC } = await module_('lmascVifa');
  const vide = (t) => !t.nom_fr || /à compléter|placeholder/i.test(String(t.nom_fr));
  const vifa = ALL_TYPES_DE_LMASC.filter((t) => !vide(t));
  const chroma2 = JSON.parse(lire('lmascChroma2')).filter((t) => !vide(t));
  return {
    titre: 'Types de Décodage Énergétique de la Lignée masculine (Lmasc)',
    memes_cles: true,      // un type porte la même clé dans VIFA et dans Chroma 2 : le stade le plus haut remplace
    description: 'Les types DE Lmasc organe par organe (Reins KI, Foie LR, Rate SP) : conflits Hamer, Sabbah, Séphiroth et '
      + 'Lmasc, émotion MTC, élément, méridiens, points clés, heure, dimension et porte Gu Zheng 蠱症 (ex-Phantom Matrix), chakras, Gu, gel couleur, '
      + 'direction et points de la Rose des Vents.',
    versions: [
      version('lmascVifa', `${vifa.length} types renseignés`, vifa.map((t) => ({ cle: t.typeId, ...t }))),
      version('lmascChroma2', `${chroma2.length} types renseignés`, chroma2.map((t) => ({ cle: t.typeId, ...t }))),
    ],
  };
}

async function sephiroth() {
  const arbre = await module_('sephArbre');
  const tsx = lire('sephNoms');
  const debut = tsx.indexOf('export const SEPH_NOMS');
  if (debut < 0) throw new Error('séphiroth : la table SEPH_NOMS du Décodeur est introuvable');
  const bloc = tsx.slice(debut);
  const objet = bloc.slice(bloc.indexOf('= {') + 2, bloc.indexOf('\n};') + 2);
  const noms = Function(`"use strict"; return (${objet});`)();
  const swift = lire('tores');
  const parId = Object.fromEntries(arbre.SEPHIROTH.map((s) => [s.id, s.name]));
  const attributions = Object.entries(arbre.DEFAULT_ATTRIBUTIONS)
    .map(([hex, ids]) => ({ cle: hex, teinte: hex, sephiroth: ids.map((i) => parId[i] ?? i),
                            concept: arbre.CONCEPT_TAGS[hex] ?? null }));
  const concepts = Object.entries(arbre.CONCEPT_TAGS).filter(([hex]) => !(hex in arbre.DEFAULT_ATTRIBUTIONS))
    .map(([hex, c]) => ({ cle: hex, teinte: hex, sephiroth: [], concept: c }));
  return {
    titre: 'Arbre des Séphiroth chromatique et Tores de Lumière',
    description: 'Les dix séphirah : nom, Monde, thème de transgression, chemins ; les teintes de la Palette attribuées à '
      + 'chaque séphirah et leurs concepts ; les Tores de Lumière (élément, côté, Monde kabbalistique, planète, métal), les '
      + 'sept Rayons (qualité, couleur) et les émotions EM (organe, méridien, couleur).',
    versions: [
      version('sephNoms', 'Séphiroth : nom, Monde, thème', Object.entries(noms).map(([id, v]) => ({ cle: v.name, numero: Number(id), ...v }))),
      version('sephArbre', 'Arbre chromatique : teintes attribuées et concepts', [...attributions, ...concepts,
        ...arbre.SEPHIROTH_PATHS.map(([a, b]) => ({ cle: `chemin ${parId[a]}–${parId[b]}`, chemin: [parId[a], parId[b]] }))]),
      version('tores', 'Tores de Lumière : séphirah, Rayons, émotions EM', [
        ...tableauSwift(swift, 'SEPHIROTH', 'Sephira').map(({ x, y, color, stroke, ...s }) => ({ cle: s.nom, genre: 'séphirah', ...s })),
        ...tableauSwift(swift, 'RAYONS', 'Rayon').map(({ color, ...r }) => ({ cle: `Rayon ${r.num}`, genre: 'rayon', ...r })),
        ...tableauSwift(swift, 'EMOTIONS_EM', 'EmotionEM').map(({ color, editable, ...e }) => ({ cle: e.meridien, genre: 'émotion EM', ...e })),
      ]),
    ],
  };
}

async function wuShen() {
  const w = await module_('wuShen');
  const vifa = await module_('dpmVifa');
  const pro = await module_('dpmPro');
  const dpm = (p) => ({ cle: p.id, ...p });
  return {
    titre: 'Wu Shen et DynaPathoMu',
    description: 'Les cinq esprits Wu Shen (organe, élément, émotion, vertu, sens, tissu, saison, psyché, pathologie, Gu '
      + 'associé, risque de fragmentation), les vingt paires d\'esprits (cycle Sheng/Ke, dynamique d\'organe, cascade '
      + 'émotionnelle, pathologie croisée, pierre, axe méridien) et les cascades pathologiques DynaPathoMu (signature, '
      + 'transmission, impact, libération, restauration).',
    versions: [
      version('wuShen', 'Les 5 esprits et leurs 20 paires', [
        ...w.wuShen.map((e) => ({ cle: e.id, genre: 'esprit', ...e })),
        ...Object.entries(w.PAIR_DATA).map(([paire, p]) => ({ cle: paire, genre: 'paire', ...p })),
      ]),
      version('dpmVifa', `DynaPathoMu · ${vifa.dpmPatterns.length} cascades`, vifa.dpmPatterns.map(dpm)),
      version('dpmPro', `DynaPathoMu · ${pro.DPMPattern.all.length} cascades`, pro.DPMPattern.all.map(dpm)),
    ],
  };
}

async function hdom() {
  const anc = await module_('dimAncrage');
  const pro = await module_('chakrasPro', 'dimModeles');
  const portesSwift = lire('portes');
  const dims = (liste) => liste.flatMap((d) => [
    { cle: d.label, genre: 'dimension', num: d.num, label: d.label, description: d.description },
    ...(d.chakras ?? []).map((c) => ({ cle: `${d.label.split(' ')[0]} #${c.num ?? '–'} ${c.nom}`, genre: 'chakra',
      dimension: d.label, num: c.num, nom: c.nom, issues: c.issues?.length ? c.issues : undefined,
      cim: c.cimCodes?.length ? c.cimCodes : undefined })),
  ]);
  return {
    titre: 'Chakras hDOM par dimension et portes Gu Zheng 蠱症 (ex-Phantom Matrix)',
    description: 'Les dimensions (D1 à D9, D22, D99) et leurs chakras numérotés avec leurs enjeux et codes CIM ; les '
      + 'programmes de protection Gui ; les portes énergétiques d\'entrée, temporaires et permanentes (point, condition, statut).',
    versions: [
      version('portes', 'Portes énergétiques d\'entrée', [
        ...appelsSwift(portesSwift, 'PorteEnergetique').filter((p) => p.point !== undefined)
          .map((p) => ({ cle: p.point || p.nom, genre: p.isPermanent ? 'porte permanente' : 'porte temporaire', ...p })),
        ...appelsSwift(portesSwift, 'PorteChakraInfo').map((c) => ({ cle: c.sanskrit, genre: 'chakra des portes', ...c })),
      ]),
      version('dimAncrage', `Dimensions d'Ancrage · ${anc.DIMENSIONS.length}`, [
        ...dims(anc.DIMENSIONS),
        ...anc.PROGRAMMES_PROTECTION_GUI.map((p) => ({ cle: p.label, genre: 'programme de protection Gui', ...p })),
      ]),
      version('chakrasPro', `Catalogue Pro Core · ${pro.DimensionCatalog.all.length} dimensions`, dims(pro.DimensionCatalog.all)),
    ],
  };
}

// ── Le dodécaèdre : les 12 faces = les 12 branches terrestres ─────────────────────────────────────────────────────
// Le fichier Swift du socle est COMPILÉ tel quel (swiftc) et écrit lui-même ses douze faces : aucune table recopiée.
const GEN_DODECA = `import Foundation
struct Face: Encodable { let face: Int; let branche: String; let rang: String; let fenetre: String; let meridien: String
  let meridien_fr: String; let element: String; let grenier: Bool; let harmonie: String; let opposition: String
  let triangle: String; let linggui: Int }
struct Sortie: Encodable { let faces: [Face]; let pointes: [String]; let contraintes: [String]; let appariement: String
  let formule: String; let diviseur: String; let reste: String; let provenance: String; let confluence: [String]
  let but: String; let valeurs: [[String]]; let niveaux: [[String]] }
let s = Sortie(
  faces: EarthlyBranch.allCases.map { b in Face(face: b.face, branche: b.title, rang: b.rankLabel, fenetre: b.hourLabel,
    meridien: b.meridianCode, meridien_fr: b.meridianLabel, element: b.elementLabel, grenier: b.isEarthGranary,
    harmonie: b.harmony.title, opposition: b.opposition.title, triangle: b.triangleLabel, linggui: b.lingguiValue) },
  pointes: DodecaedreDoctrine.pointes, contraintes: DodecaedreDoctrine.contraintes, appariement: DodecaedreDoctrine.appariement,
  formule: LingguiBafa.formula, diviseur: LingguiBafa.divisor, reste: LingguiBafa.remainderRule,
  provenance: LingguiBafa.provenance, confluence: LingguiBafa.confluentPoints, but: LingguiBafa.purpose,
  valeurs: LingguiBafa.valueGroups.map { ["\\($0.value)", $0.stems, $0.branches] },
  niveaux: SavoirNiveau.allCases.map { [$0.titre, $0.stadeLabel, $0.destinataire] })
let e = JSONEncoder(); e.outputFormatting = [.sortedKeys]
print(String(data: try! e.encode(s), encoding: .utf8)!)
`;

// Les phrases d'un bloc("<titre>", [ … ]) de l'écran de Chroma 5, telles quelles (concaténations Swift jointes).
function blocVue(swift, titre) {
  const debut = swift.indexOf(`bloc("${titre}", [`);
  if (debut < 0) throw new Error(`bloc introuvable dans l'écran du dodécaèdre : ${titre}`);
  let i = swift.indexOf('[', debut) + 1, prof = 1, dans = false, cour = '', elements = [], lit = '';
  for (; i < swift.length && prof > 0; i++) {
    const c = swift[i];
    if (dans) { if (c === '\\' && swift[i + 1] === '"') { lit += '"'; i++; } else if (c === '"') { dans = false; cour += lit; lit = ''; } else lit += c; continue; }
    if (c === '"') dans = true;
    else if (c === '[' || c === '(') prof++;
    else if (c === ']' || c === ')') prof--;
    else if (c === ',' && prof === 1) { elements.push(cour); cour = ''; }
  }
  if (cour) elements.push(cour);
  return elements.map((e) => e.trim()).filter(Boolean);
}

async function dodecaedre() {
  writeFileSync(join(COPIES, 'main.swift'), GEN_DODECA);
  const bin = join(COPIES, 'dodeca');
  execFileSync('swiftc', ['-O', chemin('dodeca'), join(COPIES, 'main.swift'), '-o', bin], { stdio: ['ignore', 'ignore', 'inherit'] });
  const d = JSON.parse(execFileSync(bin, { encoding: 'utf8' }));
  const source = lire('dodeca');
  const doctrine = (source.match(/Doctrine validée par Patrick[\s\S]*?portail du miroir\./) || [''])[0].replace(/\n\/\/\s*/g, ' ');
  const vue = lire('dodecaVue');
  const porte = blocVue(vue, "La branche comme porte d'organe");
  const modes = blocVue(vue, "Les deux modes d'ouverture");
  const pourFace = (t, f) => t.replace(/\\\(branch\.title\)/g, f.branche).replace(/\\\(branch\.meridianCode\)/g, f.meridien)
    .replace(/\\\(branch\.hourLabel\)/g, f.fenetre);
  const cle = (f) => `Face ${f.face} — ${f.branche}`;
  const n1 = (f) => ({ cle: cle(f), face: f.face, branche: f.branche, rang: f.rang, fenetre: `${f.fenetre} (Na Zi Fa)`,
    meridien: `${f.meridien} — ${f.meridien_fr}`, ligne_du_temps: `face ${f.face} du dodécaèdre`,
    la_face: [`5 pointes — ${d.pointes.join(' · ')}`, '5 arêtes — les 5 Wu-Shen'], ce_que_la_geometrie_impose: d.contraintes });
  const n2 = (f) => ({ ...n1(f), element: f.element,
    ...(f.grenier ? { terre: 'Branche de Terre — charnière de saison. Dite « grenier » ou « tombe » : elle absorbe et stocke la '
      + "mémoire de l'élément qui s'achève. Nuance déterminante en décodage." } : {}),
    harmonie_六合: f.harmonie, opposition_六沖: f.opposition, triangle_三合: f.triangle, appariement: d.appariement });
  const n3 = (f) => ({ ...n2(f), porte_d_organe: porte.map((t) => pourFace(t, f)), modes_d_ouverture: modes,
    linggui_bafa: { calcul: [d.formule, d.diviseur, d.reste], valeur_de_la_branche: f.linggui,
      valeurs: d.valeurs.map(([v, troncs, branches]) => `${v} = ${troncs} / ${branches}`), provenance: d.provenance },
    points_de_confluence: d.confluence, but: d.but });
  const doc = { cle: 'Dodécaèdre — les 12 faces', doctrine, niveaux: d.niveaux.map(([t, st, qui]) => `${t} : à partir de ${st} — ${qui}`) };
  const niveau = (nom, stade, faire) => ({ ...version('dodeca', nom, [doc, ...d.faces.map(faire)]), stade });
  return {
    titre: 'Dodécaèdre — les 12 faces, les 12 branches terrestres (地支) et le Linggui Bafa',
    memes_cles: true,      // une face porte la même clé aux trois niveaux : le niveau le plus haut lisible la remplace
    description: 'Les 12 faces pentagonales du dodécaèdre de Chroma 5 = les 12 branches terrestres = les 12 lignes des temps : '
      + 'branche (Zǐ…Hài), rang, fenêtre horaire Na Zi Fa et méridien (face 5 = 辰 Chén, 7 h – 9 h, ST Estomac) ; puis '
      + "élément, branches de Terre, harmonies 六合, oppositions 六沖, triangles 三合 ; puis l'usage opératoire : porte "
      + "d'organe, Na Zi / Na Jia, calcul Linggui Bafa, points de confluence.",
    versions: [
      niveau("Niveau 1 — L'image (face, branche, fenêtre, méridien)", 2, n1),
      niveau('Niveau 2 — La structure (élément, harmonie, opposition, triangle)', 3, n2),
      { ...niveau("Niveau 3 — L'usage opératoire (porte d'organe, Na Zi / Na Jia, Linggui Bafa)", 5, n3),
        source: `${S.dodeca[0]}/${S.dodeca[1]} · ${S.dodecaVue[0]}/${S.dodecaVue[1]}` },
    ],
  };
}

// ── La table des méridiens de Priv 4 VIFA : 12 méridiens de jour, 8 vaisseaux extraordinaires ────────────────────
const GEN_MERIDIENS = `import Foundation
let lignes: [[String: Any]] = SVLBHMeridiens20.tous.map { m in
  var d: [String: Any] = [:]
  for c in Mirror(reflecting: m).children { if let k = c.label { d[k] = c.value } }
  return d
}
let data = try! JSONSerialization.data(withJSONObject: lignes, options: [.sortedKeys])
print(String(data: data, encoding: .utf8)!)
`;

// Un fichier Swift du cœur, compilé tel quel avec un main qui écrit ses données en JSON.
function swiftEnJSON(k, principal, nom) {
  const dossier = mkdtempSync(join(tmpdir(), `savoir-${nom}-`));
  writeFileSync(join(dossier, 'main.swift'), principal);
  const bin = join(dossier, nom);
  // 02.12.2026 (digisha) : le cœur importe désormais svlbh-socle (`@_spi(Coeur) import SVLBHSocle`, 686ab22) ; la table n'en
  // a pas besoin pour se compiler seule — on compile une copie sans cette ligne, le reste tel quel.
  const source = join(dossier, basename(chemin(k)));
  writeFileSync(source, lire(k).replace(/^@_spi\(\w+\) import SVLBHSocle\n|^import SVLBHSocle\n/m, ''));
  execFileSync('swiftc', ['-O', source, join(dossier, 'main.swift'), '-o', bin], { stdio: ['ignore', 'ignore', 'inherit'] });
  return JSON.parse(execFileSync(bin, { encoding: 'utf8' }));
}

// ── Les trois joyaux de Chong Mai : des images sans texte. Leur description est écrite ici ; l'empreinte git de chaque
// image la garde — une image changée arrête l'extraction jusqu'à ce que sa description soit relue.
const JOYAUX = [
  ['proteger', '7024f09b2f145357d353415eb99f2ec7b203067b', 'Protéger', 'sous le volet Protection (Yuan + Wei Qi)', '#E07B39 (orange)',
    'joyau facetté orange (commit a72e0ba, 08.08 : « faceted orange on Proteger »)', true],
  ['assecher', 'f6e74dbbf58757f1d92a20450112295f144085d1', 'Assécher', 'sous le volet Assèchement (humidité)', '#8B3A62 (prune)',
    'joyau prune (commit a72e0ba, 08.08 : « plum on Assecher »)', false],
  ['gui', '933a59a695c936e33c277ef33473592b2d2df86a', 'Gui', 'dans la section Gui 鬼', '#EA580C (orange vif)',
    "le logo de l'app VIFA lui-même (commit 607a683, 08.08, Patrick : « celui de l'app VIFA »)", false],
];
function joyauxChong() {
  return JOYAUX.map(([n, empreinte, nom, ou, couleur, source, facettes]) => {
    const f = join(DEV, S.joyaux[0], S.joyaux[1], `joyau-chong-${n}.imageset`, `joyau-chong-${n}.png`);
    const vue = execFileSync('git', ['hash-object', f], { encoding: 'utf8' }).trim();
    if (vue !== empreinte) throw new Error(`joyau-chong-${n}.png a changé (${vue}) : relire l'image et réécrire sa description`);
    return {
      cle: `Joyau ${nom}`, genre: 'joyau de Chong Mai (image)', meridien: 'Chg — Chong Mai 衝脈',
      ou: `fiche de Chong Mai, ${ou}`, couleur, ce_que_c_est: source,
      forme: "un hexagone de six sommets ronds ; le sommet du bas est plein, les cinq autres sont vides ; deux lignes fines "
        + "partent du sommet du bas vers les deux sommets hauts latéraux"
        + (facettes ? ", et deux lignes horizontales relient les sommets latéraux entre eux (les facettes)" : ''),
      statut: 'forme décrite d\'après l\'image par la voix digisha le 04.12.2026 — pas encore relue par Patrick',
    };
  });
}

// ── Le Protocole Thyroïde (Abo 79) : la page HTML écrite dans la vue, rendue en texte, section par section ─────────────
function protocoleThyroide() {
  const html = lire('thyro').split('private let thyroideHTML = )[1].split(')[0].split('<body>')[1];
  const texte = (h) => h.replace(/<svg[\s\S]*?<\/svg>/g, '').replace(/<[^>]+>/g, '').replace(/&nbsp;/g, ' ')
    .replace(/\s+/g, ' ').trim();
  const tous = (h, tag) => [...h.matchAll(new RegExp(`<${tag}[^>]*>([\\s\\S]*?)</${tag}>`, 'g'))].map((m) => texte(m[1]));
  const [tete, ...sections] = html.split(/<h2[^>]*>/);
  const titre = tous(tete, 'h1')[0];
  const sous = texte(tete.match(/class="sous-titre">([\s\S]*?)<\/div>/)[1]);
  const entrees = [];
  let conclusion = '';
  for (const sec of sections) {
    const [h2, corps] = sec.split('</h2>');
    const nom = texte(h2);
    const lignes = [...corps.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map((m) => tous(m[1], 't[dh]'));
    if (lignes.length > 1) {
      const [entete, ...rangs] = lignes;
      for (const r of rangs) entrees.push({ cle: r[0], genre: `repère du Protocole Thyroïde`, [entete[1]]: r[1] });
    }
    const sansListe = corps.replace(/<ol>[\s\S]*?<\/ol>/g, '').replace(/<table>[\s\S]*?<\/table>/g, '');
    const paragraphes = tous(sansListe, 'p').filter(Boolean);
    const etapes = [...(corps.match(/<ol>([\s\S]*?)<\/ol>/)?.[1] ?? '').matchAll(/<li>([\s\S]*?)<\/li>/g)].map((m) => texte(m[1]));
    const legende = tous(corps, 'div').filter((t) => t.startsWith('«'));
    if (lignes.length > 1 && paragraphes.length) { conclusion = paragraphes.join(' '); continue; }
    entrees.push({ cle: nom, genre: 'section du Protocole Thyroïde',
      ...(etapes.length ? { etapes } : {}), ...(legende.length ? { legende_du_joyau: legende } : {}),
      ...(paragraphes.length ? { texte: paragraphes } : {}) });
  }
  const pied = tous(html.split('<footer')[1] ? '<footer' + html.split('<footer')[1] : '', 'div');
  return [{
    cle: 'Abo 79 — Protocole Thyroïde', genre: 'protocole', titre, sous_titre: sous,
    ou: "onglet Méridiens MTC de VIFA, panneau à droite (iPad) quand on ouvre Gros Intestin (LI), Intestin Grêle (SI) ou Dai Mai",
    meridiens: ['LI — Gros Intestin', 'SI — Intestin Grêle', 'Dai — Dai Mai 帶脈'], sections: sections.map((sec) => texte(sec.split('</h2>')[0])),
    conclusion, pied,
  }, ...entrees];
}

async function meridiens() {
  const meridiensFull = swiftEnJSON('meridiensCoeur', GEN_MERIDIENS, 'meridiens');
  return {
    titre: 'Table des méridiens de Priv 4 VIFA — 12 méridiens et 8 vaisseaux extraordinaires',
    description: 'Les 20 méridiens MTC de la table VIFA (12 de jour : LU…LR ; 8 vaisseaux extraordinaires de nuit : Ren, Du, '
      + 'Chong Mai « Mer du Sang », Dai, Yin/Yang Wei, Yin/Yang Qiao) : élément, yin-yang, horaire, émotion, esprit Shen, '
      + 'points Yuan, Shu du dos, tonification, moxa, humidité, Luo et leurs actions, notes de protection, réchauffement et '
      + 'assèchement, risque Gu, fragment transgénérationnel, pierre associée. Et ce que l\'onglet Méridiens MTC montre en '
      + 'plus : les trois joyaux de Chong Mai (Protéger, Assécher, Gui) et, dès ST3, le Protocole Thyroïde Abo 79 (Gros '
      + 'Intestin, Intestin Grêle, Dai Mai : le geste miroir → élément → enveloppe thymique → joyau, l\'axe intestinal, '
      + 'les repères).',
    versions: [
      version('meridiensCoeur', `${meridiensFull.length} méridiens · ${meridiensFull.filter((m) => m.isNuit).length} vaisseaux extraordinaires`,
        meridiensFull.map(({ color, ...m }) => ({ cle: `${m.abbr} — ${m.fr}`, genre: m.isNuit ? 'vaisseau extraordinaire' : 'méridien de jour', ...m,
          // les joyaux que sa fiche montre dans l'onglet : à chercher par leur clé
          ...(m.id === 'Chg' ? { joyaux_de_l_onglet: JOYAUX.map((j) => `Joyau ${j[2]}`) } : {}) }))),
      version('joyaux', 'Les trois joyaux de Chong Mai', joyauxChong()),
      version('thyro', 'Protocole Thyroïde — Abo 79 (Support praticienne ST3+)', protocoleThyroide()),
    ],
  };
}

// ── Décodeur des srotas, 05.12.2026 : ce que bee srotas y a ajouté (lectures, réactivations, listes, pierres) ───────
// Patrick, 05.12 : « je veux intégrer dans le savoir diGisha le nouveau savoir de cockpit.svlbh.com/srotas les méridiens
// impliqués et les ajouts sur les srotas - je veux aussi ajouter une explication brève de ce que sont les srotas ».
// 11.12.2026 (digisha) : la liste numérotée (« ol ») de la lecture du 18 tombait sans bruit — un type de bloc inconnu
// fait maintenant échouer l'extraction au lieu de disparaître du savoir.
const blocsTexte = (blocs) => blocs.flatMap((b) =>
  b.type === 'p' ? [b.text] : b.type === 'h4' ? [`— ${b.text}`] : b.type === 'ul' ? b.items.map((i) => `• ${i}`)
    : b.type === 'ol' ? b.items.map((i, k) => `${k + 1}. ${i}`)
    : b.type === 'gradient' ? [`[${b.titre}] ${b.source}`] : b.type === 'wushen' ? ['[arbre des Cinq Esprits — Wu Shen, ci-dessous]']
    : (() => { throw new Error(`décodeur des srotas : bloc de lecture inconnu « ${b.type} »`); })());
const itemsTexte = (items) => items.map((i) => (i.description ? `${i.label} — ${i.description}` : i.label));
function srotasAjouts(d, n) {
  const libelle = (num) => { const x = n.donnees.find((y) => y.numero === Number(num)); return x ? `${num} ${x.texte_source}` : String(num); };
  const parNumero = {};
  const note = (num, champ, val) => { ((parNumero[num] ??= {})[champ] ??= []).push(val); };
  const entrees = [];
  for (const [num, lectures] of Object.entries(d.lectures?.sur ?? {})) {
    for (const l of lectures) {
      note(num, 'lectures', l.titre);
      const sur = libelle(num);
      if (l.livre) {
        entrees.push({ cle: l.titre, genre: 'lecture du décodeur (livre)', sur, intro: l.intro, source: l.source,
          dans_le_savoir: 'le livre entier s\'ouvre dans le décodeur ; son texte n\'est pas recopié ici' });
        continue;
      }
      // 11.12.2026 : une section sans titre (les lectures du 18 et du 27) est le texte de la lecture elle-même — elle n'a pas
      // d'entrée à part, dont la clé finirait par « — ».
      const titrees = l.sections.filter((s) => s.titre), sansTitre = l.sections.filter((s) => !s.titre);
      entrees.push({ cle: l.titre, genre: 'lecture du décodeur', sur, intro: l.intro, source: l.source,
        ...(titrees.length || !sansTitre.length ? { sections: titrees.map((s) => s.titre) } : {}),
        ...(sansTitre.length ? { texte: sansTitre.flatMap((s) => blocsTexte(s.blocs)) } : {}),
        ...(l.termes?.length ? { termes: l.termes.map((t) => t.titre) } : {}) });
      for (const s of titrees) {
        const iH4 = s.blocs.map((b, i) => (b.type === 'h4' ? i : -1)).filter((i) => i >= 0);
        const tete = iH4.length >= 2 ? s.blocs.slice(0, iH4[0]) : s.blocs;
        entrees.push({ cle: `${l.titre} — ${s.titre}`, genre: 'lecture du décodeur', sur, texte: blocsTexte(tete),
          ...(iH4.length >= 2 ? { parties: iH4.map((i) => s.blocs[i].text) } : {}) });
        if (iH4.length >= 2) iH4.forEach((i, k) => entrees.push({ cle: `${s.titre} — ${s.blocs[i].text}`,
          genre: 'lecture du décodeur', lecture: l.titre, sur, texte: blocsTexte(s.blocs.slice(i + 1, iH4[k + 1] ?? s.blocs.length)) }));
      }
      for (const t of l.termes ?? []) entrees.push({ cle: t.titre, genre: 'menu d\'une lecture du décodeur', lecture: l.titre, sur,
        terme_cliquable: t.terme, choix: t.multiple ? 'multiple' : 'unique', source: t.source,
        groupes: t.groupes.map((g) => ({ titre: g.titre, items: itemsTexte(g.items) })) });
      if (l.wushen) {
        const w = l.wushen;
        entrees.push({ cle: `Wu Shen — ${w.titre}`, genre: 'lecture du décodeur', lecture: l.titre, sur, sous_titre: w.sous,
          ordre: w.ordre_defaut, sheng: w.sheng, ke: w.ke, legende: w.legende, esprits: w.esprits.map((e) => `${e.name} ${e.zh} (${e.organ})`) });
        for (const { color: _c, id: _i, ...e } of w.esprits) entrees.push({ cle: `Wu Shen — ${e.name} ${e.zh} (${e.organ})`,
          genre: 'esprit Wu Shen', lecture: l.titre, sur, ...e });
      }
    }
  }
  const r = d.reactivations;
  if (r) {
    for (const num of r.sur) note(num, 'reactivations', r.titre);
    entrees.push({ cle: r.titre, genre: 'menu du décodeur', sur: r.sur.map(libelle), source: r.source, demande: r.demande,
      regle: r.regle, stages_lus: r.stages_lus,
      stages: r.stages.map((s) => `ST${s.st} · ${s.libelle} — ${s.signature} — ${s.frequence_hz} Hz`) });
  }
  for (const [num, ls] of Object.entries(d.listes?.sur ?? {})) for (const l of ls) {
    note(num, 'listes', l.titre);
    entrees.push({ cle: `${l.titre} — ${libelle(num)}`, genre: 'liste à cocher du décodeur', sur: libelle(num), source: l.source,
      items: itemsTexte(l.items) });
  }
  const pi = d.pierres;
  if (pi) {
    entrees.push({ cle: 'Pierres de l\'App Ancrage (décodeur des srotas)', genre: 'menu du décodeur', source: pi.source,
      demande: pi.demande, charge: { regle: pi.charge.regle, niveaux: pi.charge.niveaux.map((x) => `dès ${x.des} : ${x.texte}`) },
      pierres: pi.liste.map((x) => x.nom) });
    for (const { id: _i, ...x } of pi.liste) entrees.push({ cle: `Pierre — ${x.nom}`, genre: 'pierre de l\'App Ancrage', ...x });
  }
  return { entrees, parNumero };
}

// ── Le décodeur des srotas (bee srotas, 02.12.2026) ───────────────────────────────────────────────────────────────
function srotas() {
  const d = JSON.parse(lire('srotas'));
  const n = d.numerotation;
  const freq = d.frequences_vibratoires ?? {};
  const pnSur = d.programmes_negatifs?.sur ?? {};
  const bde = d.gu.biblical_dark_entity;
  const ajouts = srotasAjouts(d, n);
  const livre = lire('livreSrotas').replace(/<[^>]+>/g, '');
  const motsDuLivre = livre.match(/La seconde idée : les srotas[^]*?ni à la génération\./)?.[0];
  if (!motsDuLivre) throw new Error('livre T1 : la définition des srotas est introuvable');
  const parSrotas = n.srotas.map((s) => {
    const donnees = n.donnees.filter((x) => x.srotas_no === s.no);
    const couches = {};
    for (const x of donnees) {
      const c = n.couches[x.couche_no] ?? x.couche;
      (couches[c] ??= []).push({ numero: x.numero, code: x.code, texte_source: x.texte_source, notion: x.notion,
        ...(freq[x.numero] ? { frequences_vibratoires: freq[x.numero] } : {}) });
    }
    const ponts = n.ponts.filter((p) => p.srotas.includes(s.nom)).map((p) => `${p.pont} ${p.notion}`);
    return { cle: `${String(s.no).padStart(2, '0')} ${s.nom}`, genre: 'srotas', no: s.no, nom: s.nom, couches,
      ...(ponts.length ? { ponts } : {}) };
  });
  // Patrick, 02.12 22h5x : « j'ai un urgent besoin de nomenclature si j'écris 01 Prana bloqué dans la relation par 31 immunity
  // et 18 mucous membrane, il s'agit du contenu du tableau » — chaque numéro global (1..149) est une entrée à lui : « 31 » se
  // résout seul, avec son code SS.C.I, son srotas, sa couche et ses ponts.
  const parNumero = n.donnees.map((x) => {
    const ps = n.ponts.filter((p) => p.numeros.includes(x.numero)).map((p) => `${p.pont} ${p.notion}`);
    return { cle: `${x.numero} ${x.texte_source}`, genre: 'donnée du tableau', numero: x.numero, code: x.code,
      srotas: `${String(x.srotas_no).padStart(2, '0')} ${x.srotas}`, couche: `${x.couche_no} ${n.couches[x.couche_no] ?? x.couche}`,
      texte_source: x.texte_source, notion: x.notion, ...(ps.length ? { ponts: ps } : {}),
      ...(freq[x.numero] ? { frequences_vibratoires: freq[x.numero] } : {}),
      // 04.12 : les PN que le décodeur propose sur cette donnée (bee srotas, 5b6e0b6) — détail dans le savoir programmes_negatifs
      ...(pnSur[x.numero] ? { programmes_negatifs: pnSur[x.numero].map((p) => p.label) } : {}),
      // 05.12 : lectures, réactivations et listes que le décodeur ouvre sur ce numéro — chacune a son entrée
      ...(ajouts.parNumero[x.numero] ?? {}) };
  });
  // 04.12.2026, Patrick : « la table des bee srotas a été validée par patrick hier » (03.12). Sa parole fait foi : tant que
  // le spec garde « pas encore validés » (le décodeur est en cours de modification par sa voix), la validation est écrite ici.
  const statutPonts = n.ponts_statut ?? '';
  const etatPonts = /pas encore valid/i.test(statutPonts)
    ? { validation: 'table validée par Patrick le 03.12.2026 (« la table des bee srotas a été validée par patrick hier », 04.12)' }
    : /^valid/i.test(statutPonts) ? { validation: statutPonts } : statutPonts ? { statut: statutPonts } : {};
  const ponts = n.ponts.map((p) => ({ cle: `${p.pont} ${p.notion}`, genre: 'pont entre srotas', ...p, ...etatPonts }));
  const { liste: _l, ...emotion } = d.emotion_code;
  const usage = [
    { cle: 'Srotas — qu\'est-ce que les srotas ? (définition)', genre: 'définition',
      texte: 'Les srotas (sanskrit, « canaux » ; pluriel srotāṃsi) sont, en Ayurvéda, les canaux du corps : ce qui nourrit, ce qui '
        + 'respire, ce qui pense, tout circule dans des canaux qui peuvent se boucher, fuir ou refluer. Le décodeur en lit '
        + `${n.srotas.length} (${n.srotas.map((s) => s.nom).join(', ')}), chacun en 4 couches : ses fonctions, sa racine (Mūla), `
        + 'son chemin (Marga) et son ouverture (Mukha). Pour SVLBH, certains canaux ne s\'arrêtent ni à la peau ni à la '
        + 'génération : les charges des lignées y descendent comme dans des « tuyaux ancestraux ». Lire un srotas, c\'est '
        + 'nommer la donnée du tableau (son numéro) où le canal est bloqué dans la relation.',
      mots_de_patrick: motsDuLivre, source_des_mots: `${S.livreSrotas[2]} — ${S.livreSrotas[0]}/${S.livreSrotas[1]} (${commit('livreSrotas')})` },
    { cle: 'Décodeur des srotas — lecture', genre: 'mode d\'emploi', par: d.par, version: d.version, source: d.source,
      nomenclature: '« 01 Prāna ⟵ 31 · 18 » = le srotas 01 Prāna bloqué dans la relation par les données n° 31 et n° 18 du tableau '
        + '(numéro global 1..N, unique) ; « 01 » seul = un srotas, « P07 » = un pont.',
      numerotation: n.schema, couches: n.couches, points: d.points,
      interrupteur_disembodied_entities: d.interrupteur_disembodied_entities },
    { cle: 'Emotion Code', genre: 'menu du décodeur', ...emotion },
    { cle: 'Gu — les 17 types', genre: 'menu du décodeur', liste: d.gu.liste, source: d.gu.source },
    ...Object.values(d.choix_unique).map((c) => ({ cle: c.titre, genre: 'menu du décodeur (choix unique)', options: c.options })),
    { cle: 'Body Parts or System affected', genre: 'menu du décodeur', ...d.body_parts_or_system_affected },
    { cle: 'Fréquences vibratoires (température du corps)', genre: 'menu du décodeur', par_numero: freq },
  ];
  return {
    titre: 'Décodeur des srotas — 16 srotas × 4 couches, ponts, Gu',
    description: `Le décodeur des srotas de bee srotas (${d.version}) : les ${n.srotas.length} srotas (Prāna, Ambu, Anna…), `
      + `chacun en 4 couches (Fonctions, Mūla racine, Marga chemin, Mukha ouverture) — ${n.donnees.length} données numérotées `
      + `(code SS.C.I) ; les ${n.ponts.length} ponts entre srotas par notion (cœur, communication…) ; les points d'arrivée et `
      + 'de consolidation ; les menus : Emotion Code, les 17 Gu, Dark Entities & Spirit Attachments, Body Parts or System '
      + 'affected, fréquences vibratoires. Nomenclature : « 01 Prāna bloqué par 31 et 18 » = le srotas n° 01 et les données '
      + 'n° 31 et 18 du tableau (numéro global, unique) — cherche chaque numéro par sa clé (« 31 »). Contient aussi la '
      + 'définition des srotas (« qu\'est-ce que les srotas »), les lectures ouvertes sur un numéro (102 : fibromes utérins et '
      + 'les méridiens MTC impliqués — SP, LR, CV15/Vaisseau Conception, KI —, totems, portails, alphabet sacré, Wu Shen ; '
      + '37 : l\'allèle ApoE et la libération lymphatique ; 12 : le Livre d\'Enoch ; 18 : la muqueuse gastro-intestinale ; 27 : la '
      + 'jonction iléocæcale), les réactivations de fréquences bloquées '
      + '(83), les listes à cocher (AOC, Auto-Soin, Abondance Phase VIII) et les 8 pierres de l\'App Ancrage.',
    versions: [
      version('srotas', `${n.srotas.length} srotas · ${n.donnees.length} données · ${n.ponts.length} ponts`,
        [...usage, ...parSrotas, ...parNumero, ...ponts, ...ajouts.entrees]),
      { ...version('srotas', 'Biblical Dark Entity — types', [
        { cle: 'Biblical Dark Entity', genre: 'type de Gu (ST5+)', types: bde.types }]), stade: bde.stade_min },
    ],
  };
}

// ── Énergies parasitaires : permanentes et temporaires (socle, Provocation v4.8.0) ───────────────────────────────────
// 15.12.2026 (carte 3113f4bd) : Patrick insère des énergies à une PLACE de la liste (« 15 devient 16 et tous se décalent »),
// mais les soins enregistrés portent déjà les numéros d'avant (« temporary-14 » = Sarcasm). Le socle garde donc le numéro
// comme CLÉ et range son tableau dans l'ordre de Patrick : le RANG est la place dans le tableau. Une énergie ajoutée prend
// une clé neuve. DiGiSha lit le rang (ce que la praticienne voit) et la clé quand elle diffère (ce que le soin enregistre).
let catalogueLu = null;
function catalogueEnergies() {
  if (catalogueLu) return catalogueLu;
  const sw = lire('parasites');
  // l'identifiant que les soins enregistrent (« temporary-14 ») : le type puis la CLÉ, jamais le rang
  if (!sw.includes('public var id: String { "\\(type.rawValue)-\\(numero)" }'))
    throw new Error('énergies parasitaires : l\'identifiant enregistré n\'est plus « <type>-<numero> »');
  const famille = (nom, libelle, type) => {
    const l = tableauSwift(sw, nom, 'ParasiteEnergy');
    if (!l.length) throw new Error(`énergies parasitaires : tableau ${nom} illisible`);
    const cles = l.map((e) => Number(e.numero));
    if (cles.some((c) => !Number.isInteger(c) || c < 1) || new Set(cles).size !== cles.length)
      throw new Error(`énergies parasitaires : les clés des ${libelle}s ne sont plus des numéros distincts`);
    return l.map((e, i) => {
      const rang = i + 1, cle = Number(e.numero), autre = cle !== rang;
      // la clé de l'entrée ne porte que le rang : « temporaire 14 » doit ouvrir la 14e de la liste, pas celle de clé 14
      return { cle: `${e.nom} (${libelle} ${rang})`, genre: `énergie parasitaire ${libelle}`,
        numero: rang, ...(autre ? { cle_enregistree: cle } : {}), id_enregistre: `${type}-${cle}`,
        nom: e.nom, description: e.description, niveau: e.niveau, liberation: e.liberation, famille: libelle };
    });
  };
  const perm = famille('permanentes', 'permanente', 'permanent');
  const temp = famille('temporaires', 'temporaire', 'temporary');
  const deplacees = [...perm, ...temp].filter((e) => e.cle_enregistree)
    .map((e) => `${e.id_enregistre} = ${e.nom} (${e.famille} ${e.numero})`);
  catalogueLu = { sw, perm, temp, deplacees };
  return catalogueLu;
}

function energiesParasitaires() {
  const { sw, perm, temp, deplacees } = catalogueEnergies();
  const tete = sw.split('\n').filter((l) => l.startsWith('//')).slice(0, 3).map((l) => l.replace(/^\/\/\s?/, '')).join(' ');
  const usage = [
    { cle: 'Énergies parasitaires — comment lire', genre: 'usage', classification: tete,
      familles: {
        [`permanentes (${perm.length})`]: 'l\'héritage lignager — niveaux D7-D11 pour l\'essentiel ; couleur #8B5CF6',
        [`temporaires (${temp.length})`]: 'le situationnel — niveaux D1-D6 ; couleur #10B981' },
      champs: 'numéro = le rang dans sa famille (la place dans la liste de Patrick, ce que la praticienne voit), nom, '
        + 'description, niveau (dimensions hDOM), libération ; id_enregistre, l\'identifiant que les soins enregistrent '
        + '(« temporary-14 ») ; cle_enregistree quand la clé diffère du rang',
      rang_et_cle: 'Patrick insère une énergie à une place de la liste : celles qui suivent descendent d\'un rang. La CLÉ, '
        + 'elle, ne bouge jamais : c\'est le numéro que les soins enregistrent (« temporary-14 », energies.temporaires). '
        + 'Une énergie ajoutée prend une clé neuve. Un numéro venu d\'un soin enregistré est donc une clé : cherche son '
        + 'identifiant tel quel (« temporary-14 »). Un numéro dit par la praticienne ou lu dans l\'app est un rang '
        + '(« temporaire 16 »).',
      cles_qui_different_du_rang: deplacees.length ? deplacees : 'aucune : chaque clé est égale à son rang',
      dans_l_app: 'onglet Épuisement : deux colonnes PERMANENTES et TEMPORAIRES, une énergie choisie par case' },
    { cle: `Énergies parasitaires permanentes (${perm.length})`, genre: 'liste',
      items: perm.map((e) => `${e.numero}. ${e.nom}${e.cle_enregistree ? ` (clé ${e.cle_enregistree})` : ''}`) },
    { cle: `Énergies parasitaires temporaires (${temp.length})`, genre: 'liste',
      items: temp.map((e) => `${e.numero}. ${e.nom}${e.cle_enregistree ? ` (clé ${e.cle_enregistree})` : ''}`) },
  ];
  return {
    titre: `Énergies parasitaires — ${perm.length} permanentes, ${temp.length} temporaires`,
    description: `La classification des énergies parasitaires du socle des apps (onglet Épuisement) : ${perm.length} permanentes `
      + `(l'héritage lignager, D7-D11 pour l'essentiel : Anchors, Chains, and Hooks, Black Magick, Core Wound, Evil Eye, Hex…) et `
      + `${temp.length} temporaires (le situationnel, D1-D6 : Addiction Energy, Gaslighting Energy, Psychic Attack, Vampire Energy…). `
      + 'Chacune porte sa description, son niveau et sa libération. Cherche une énergie par son nom (« Evil Eye »), par '
      + 'famille et rang, la place que la praticienne voit dans la liste (« permanente 14 »), ou par la clé qu\'un soin '
      + 'enregistré porte quand elle diffère du rang (« clé 14 »). Dès ST3, la fiche d\'une génération de l\'onglet : Phases (Survie, Pouvoir, '
      + 'Expression, Déconnexion), Statut, ouvertures temporaires et permanentes, Gu, méridiens, Abuseur et Victime ; et les '
      + '8 pierres de la séance avec leur fiche d\'enseignement (Tourmaline noire, Obsidienne noire, Nuummite, Shungite, '
      + 'Aegyrine, Apache Tears, Labradorite, Kyanite noire), la charge qui dit combien en poser. Dès ST4, la fenêtre « Énergies '
      + 'parasites qui m\'épuisent » de la Clé électro Mac : ses parties, la suite des générations G1, G2… (validées, méridien '
      + 'dominant), le Fork galactique, le dosage des pierres, les soins enregistrés et leur rappel.',
    versions: [version('parasites', `${perm.length} permanentes · ${temp.length} temporaires`, [...usage, ...perm, ...temp]),
      version('epuisement', 'Fiche d\'une génération : Phases, Statut, ouvertures, Gu, méridiens, Abuseur / Victime',
        ficheGenerationEpuisement()),
      pierresEpuisement(),
      fenetreEpuisementMac()],
  };
}

// Les chaînes « clé: "valeur" » d'un bloc Swift (les tableaux et les appels imbriqués sont lus à part).
const champsSwift = (bloc) => Object.fromEntries([...bloc.matchAll(/(\w+):\s*"((?:[^"\\]|\\.)*)"/g)]
  .map((m) => [m[1], chaineSwift(m[2])]));
const tableauDeChaines = (bloc, nom) => {
  const m = bloc.match(new RegExp(`${nom}:\\s*\\[([^\\]]*)\\]`));
  return m ? [...m[1].matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((x) => chaineSwift(x[1])) : null;
};

// 14.12.2026 : les 8 pierres de la séance Épuisement (socle) — rôle, placement, purification — et leur fiche
// d'enseignement ; la charge qui dit combien en poser. ST3, comme la fiche d'une génération.
function pierresEpuisement() {
  const quoi = 'Pierres d\'Épuisement';
  const sw = lire('pierres'), fi = lire('pierresFiches');
  const d = sw.indexOf('public let pierresReference'), f = sw.indexOf('public enum ChargeAudit');
  if (d < 0 || f < 0) throw new Error(`${quoi} : pierresReference ou ChargeAudit introuvable`);
  const specs = sw.slice(d, f).split('PierreSpec(').slice(1).map(champsSwift);
  const fiches = Object.fromEntries(fi.split(/d\["\w+"\] = PierreEnseignement\(/).slice(1)
    .map((b) => ({ ...champsSwift(b), absorbe: tableauDeChaines(b, 'absorbe') })).map((x) => [x.id, x]));
  const CHAMPS_SPEC = ['id', 'nom', 'latin', 'role', 'placement', 'purification'];
  const CHAMPS_FICHE = ['formule', 'signature', 'contexte', 'usage'];
  if (specs.length !== 8 || Object.keys(fiches).length !== 8) throw new Error(`${quoi} : ${specs.length} pierres, ${Object.keys(fiches).length} fiches`);
  for (const p of specs) {
    for (const c of CHAMPS_SPEC) if (!p[c]) throw new Error(`${quoi} : ${p.id ?? '?'} sans ${c}`);
    const fiche = fiches[p.id];
    if (!fiche) throw new Error(`${quoi} : ${p.id} sans fiche d'enseignement`);
    for (const c of CHAMPS_FICHE) if (!fiche[c]) throw new Error(`${quoi} : fiche ${p.id} sans ${c}`);
    if (!fiche.absorbe?.length) throw new Error(`${quoi} : fiche ${p.id} sans « absorbe »`);
  }
  // la durée par défaut : `id == "obsid" ? 5 : 7`
  const jours = sw.match(/var defaultDays: Int \{ id == "(\w+)" \? (\d+) : (\d+) \}/);
  if (!jours) throw new Error(`${quoi} : la durée par défaut a changé de forme`);
  const joursDe = (id) => Number(id === jours[1] ? jours[2] : jours[3]);
  const charge = sw.slice(f, sw.indexOf('// MARK:', f));
  const seuils = [...charge.matchAll(/if n >= (\d+)\s*\{ return \("([^"]+)"/g)].map((m) => ({ n: Number(m[1]), texte: m[2] }));
  const modere = charge.match(/\n\s*return \("([^"]+)", "#[0-9A-Fa-f]{6}"\)\n/)?.[1];
  const idsProt = charge.match(/idsProtection = \[([^\]]+)\]/)?.[1].match(/"(\w+)"/g)?.map((x) => x.slice(1, -1));
  if (seuils.length !== 2 || !modere || !idsProt?.length) throw new Error(`${quoi} : la charge de la séance a changé de forme`);
  const nomDe = (id) => specs.find((p) => p.id === id)?.nom ?? id;
  const [severe, critique] = [...seuils].sort((a, b) => a.n - b.n);
  const usage = {
    cle: 'Pierres de la séance Épuisement — comment lire', genre: 'usage',
    texte: `Dans l'onglet Épuisement (et dans la fenêtre Épuisement de la Clé électro Mac), « Pierres » ouvre les ${specs.length} `
      + 'pierres de protection de la séance. Chacune porte son rôle, son placement et sa purification. Une pierre posée '
      + 'montre son dosage, et son nom ouvre sa fiche d\'enseignement : formule, signature, ce qu\'elle absorbe, « Contexte '
      + 'SVLBH » et « Usage en accompagnement ».',
    charge: [`moins de ${severe.n} phrases auditées non libérées : « ${modere} »`,
      `${severe.n} et plus : « ${severe.texte} »`, `${critique.n} et plus : « ${critique.texte} »`],
    la_charge_se_compte: 'sur les phrases auditées NON libérées de l\'Audit en cours : libérer n\'est pas effacer, la séance '
      + 'garde sa trace',
    pierres_qui_protegent_les_phrases_auditees: idsProt.map(nomDe),
    duree_par_defaut: `${jours[3]} jours ; ${nomDe(jours[1])} : ${jours[2]} jours`,
    fiches_source: `${S.pierresFiches[0]}/${S.pierresFiches[1]} (${commit('pierresFiches')})`,
  };
  const liste = { cle: `Les ${specs.length} pierres de protection de la séance Épuisement`, genre: 'liste',
    items: specs.map((p) => `${p.nom} · ${p.latin}`) };
  const pierres = specs.map((p) => {
    const fiche = fiches[p.id];
    return { cle: `Pierre de protection — ${p.nom} · ${p.latin}`, genre: 'pierre de la séance Épuisement',
      nom: p.nom, latin: p.latin, role: p.role, placement: p.placement, purification: p.purification,
      jours_par_defaut: joursDe(p.id), formule: fiche.formule, signature: fiche.signature, absorbe: fiche.absorbe,
      contexte_svlbh: fiche.contexte, usage_en_accompagnement: fiche.usage };
  });
  return version('pierres', `Les ${specs.length} pierres de la séance et leurs fiches d'enseignement`, [usage, liste, ...pierres]);
}

// 14.12.2026 : la fenêtre « Énergies parasites qui m'épuisent » de la Clé électro Mac, lue dans son code — ses parties dans
// l'ordre, la suite des générations, le Fork galactique, la feuille des pierres, les soins enregistrés. ST4.
function fenetreEpuisementMac() {
  const quoi = 'Fenêtre Épuisement (Clé électro Mac)';
  const vue = lire('epuisementVue'), seance = lire('epuisementSeance'), payload = lire('epuisementPayload');
  const CH = String.raw`"((?:[^"\\]|\\.)*)"`;
  const un = (code, re, nom) => { const m = code.match(re); if (!m) throw new Error(`${quoi} : ${nom} introuvable`); return m[1]; };
  const exige = (code, ou, textes) => {
    for (const t of textes) if (!code.includes(t)) throw new Error(`${quoi} : ${ou} ne dit plus « ${t} »`);
  };
  const entre = (code, debut, fin, nom) => {
    const d = code.indexOf(debut), f = d < 0 ? -1 : code.indexOf(fin, d + debut.length);
    if (d < 0 || f < 0) throw new Error(`${quoi} : ${nom} introuvable`);
    return code.slice(d, f);
  };
  // une interpolation Swift \(…) se lit « … »
  const lisible = (s) => chaineSwift(s).replace(/\\\([^)]*\)+/g, '…');

  const corps = entre(vue, 'struct EpuisementVueMac: View', '/// Le bandeau du soin rappelé', 'le corps de la fenêtre');
  const titre = chaineSwift(un(corps, new RegExp(String.raw`Text\(${CH}\)\s*\n\s*\.font\(\.title3\.bold\(\)\)`), 'le titre'));
  const lignes = [...corps.matchAll(new RegExp(String.raw`ligne\(${CH}, systemImage`, 'g'))].map((m) => chaineSwift(m[1]));
  if (lignes.length !== 3) throw new Error(`${quoi} : ${lignes.length} lignes en tête au lieu de 3`);
  // l'ordre des parties, tel que le corps les empile
  const ordre = [['ProvocationDeCh(session: session)', 'le bloc « Énergies Parasitaires »'],
    ['méridien dominant', '« méridien dominant »'], ['ForkGalactiqueDeCh()', 'le Fork galactique'],
    ['ForEach(session.generations)', 'les générations G1, G2…'], ['Text("+ Génération")', '« + Génération »'],
    ['"Enregistrer la séance"', '« Enregistrer la séance » / « Mettre à jour le soin »']];
  const positions = ordre.map(([t]) => corps.indexOf(t));
  if (positions.some((p) => p < 0) || positions.some((p, i) => i && p < positions[i - 1]))
    throw new Error(`${quoi} : les parties de la fenêtre ont changé d'ordre ou de nom`);
  const bandeau = lisible(un(vue, new RegExp(String.raw`Text\((${'"'}Soin du [^\n]*)\)\s*\n\s*\.font\(\.callout\)`), 'le bandeau')
    .slice(1, -1));
  const nouveau = chaineSwift(un(vue, new RegExp(String.raw`Button\(${CH}\) \{ session\.detacher\(\) \}`), 'le bouton « nouveau soin »'));
  const [enregistrer, mettreAJour] = [...corps.matchAll(new RegExp(String.raw`decodageEnCours == nil \? ${CH} : ${CH}`, 'g'))]
    .map((m) => [chaineSwift(m[1]), chaineSwift(m[2])])[0] ?? [];
  if (!enregistrer) throw new Error(`${quoi} : le bouton d'enregistrement introuvable`);

  // Énergies parasitaires : deux colonnes, une pile
  const prov = entre(vue, 'private struct ProvocationDeCh', '// MARK: - GenerationRow', 'le bloc des énergies');
  const blocTitre = chaineSwift(un(prov, new RegExp(String.raw`Text\(${CH}\)\s*\n\s*\.font\(\.title3\.bold\(\)\)`), 'le titre du bloc'));
  exige(prov, 'le bloc des énergies', ['titre: "PERMANENTES (', 'titre: "TEMPORAIRES (', 'Text("Ajouter une énergie")',
    'Text("validées")', 'indices.reversed()']);
  const pile = un(prov, /Patrick, 10\.11 : « ([^»]+) »/, 'les mots de Patrick sur la pile').replace(/\s*\n\s*\/\/\s*/g, ' ');

  // Les générations
  exige(seance, 'la séance', ['generations: [EpGenerationMac] = [EpGenerationMac(n: 1)]',
    'EpGenerationMac(n: (generations.map(\\.id).max() ?? 0) + 1)',
    'for g in generations where g.validated { for m in g.meridiens', 'generations.filter(\\.validated).count']);
  const row = entre(vue, 'private struct EpGenerationRow', '// MARK: - BesoinsMenu', 'la ligne d\'une génération');
  exige(row, 'la ligne d\'une génération', ['Text("G\\(g.id)")', 'Text("Ab: \\(g.abLabel)")', 'Text("Vi: \\(g.viLabel)")',
    'Text("Gu ×\\(g.gu.count)")', 'g.statuts.insert(s)', 'guTypes(pourStage: stage)']);
  const fiche = [...row.matchAll(new RegExp(String.raw`(?:label: |Text\()${CH}`, 'g'))].map((m) => chaineSwift(m[1]))
    .filter((t) => !t.includes('\\(') && t !== '—');
  const portes = entre(vue, 'private struct PorteSelectorDeCh', '// MARK: - Fork', 'les ouvertures');
  const ouvertures = [...portes.matchAll(new RegExp(String.raw`porteMenu\(label: ${CH}`, 'g'))].map((m) => chaineSwift(m[1]));
  exige(portes, 'les ouvertures', ['Text("Réinitialiser")', 'Button("— Aucune —")', 'Text("— Sélectionner —")']);
  const champsFiche = ['Abuseur', 'Victime', ...ouvertures, ...fiche.filter((t) => t !== 'Abuseur' && t !== 'Victime')];
  if (!['Phases', 'Gui 鬼', 'Méridiens', 'Statut', 'Validée ✓'].every((t) => champsFiche.includes(t)) || ouvertures.length !== 2)
    throw new Error(`${quoi} : la fiche d'une génération a changé (${champsFiche.join(' | ')})`);
  const guInconnu = un(vue, /rangDuStade \?\? (\d+)/, 'le stade par défaut des Gu');
  const guCommentaire = un(vue, /\/\/\/ Le Gu offert suit le parcours[^\n]*\((on montre moins, jamais plus)\)/, 'la règle des Gu offerts');
  const remplieBloc = un(payload, /var remplie: Bool \{([^}]*)\}/, 'la règle « génération remplie »');
  const NOMS_CHAMPS = { abuseur: 'Abuseur', victime: 'Victime', phases: 'Phases', gu: 'Gu', meridiens: 'Méridiens',
    statuts: 'Statut', porteTemp: 'ouverture temporaire', portePerm: 'ouverture permanente', validated: 'Validée ✓' };
  const remplie = [...remplieBloc.matchAll(/!?(\w+)(?:\.isEmpty| != nil)?/g)].map((m) => m[1]).filter((c) => NOMS_CHAMPS[c])
    .map((c) => NOMS_CHAMPS[c]);
  if (remplie.length !== Object.keys(NOMS_CHAMPS).length) throw new Error(`${quoi} : la règle « génération remplie » a changé`);

  // Fork galactique
  const fork = entre(vue, 'private struct ForkGalactiqueDeCh', '#endif', 'le Fork galactique');
  const forkTextes = [...fork.matchAll(new RegExp(String.raw`(?:Text|TextField|DisclosureGroup)\(${CH}`, 'g'))]
    .map((m) => lisible(m[1]));
  exige(fork, 'le Fork galactique', ['Text("Fork galactique")', 'Text("Code séphirothique principal")',
    'DisclosureGroup("5 codes secondaires"', '(0..<5)', '@AppStorage']);
  const exemple = forkTextes.find((t) => t.startsWith('Ex:'));
  if (!exemple) throw new Error(`${quoi} : l'exemple du code séphirothique introuvable`);

  // La feuille des pierres : dosage
  const dosage = entre(vue, 'private struct EpPierreDosageMac', 'private struct ChampNombreMac', 'le dosage');
  const borne = (cle) => { const m = dosage.match(new RegExp(String.raw`value: \$p\.${cle}, in: (\d+)\.\.\.(\d+)(?:, step: (\d+))?`));
    if (!m) throw new Error(`${quoi} : les bornes de ${cle} introuvables`); return m; };
  const [vol, min, jrs] = [borne('volume'), borne('durationMin'), borne('durationDays')];
  exige(dosage, 'le dosage', ['Text("kg").tag("kg"); Text("t").tag("t")', 'Text("Volume")', 'Text("Minutes")', 'Text("Jours")']);
  exige(seance, 'la séance', ['@Published var volume: Int = 1', '@Published var unit: String = "kg"',
    '@Published var durationMin: Int = 30', 'self.durationDays = spec.defaultDays']);
  const minDefaut = un(seance, /@Published var durationMin: Int = (\d+)/, 'la durée par défaut');
  exige(vue, 'la feuille des pierres', ['Text("Pierres posées")', 'p.validated.toggle()', 'Text(p.spec.purification)',
    'Text("Contexte SVLBH")', 'Text("Usage en accompagnement")', 'ChargeAudit.niveau(chargeAuditee)']);
  const sansPrescription = un(seance, /\/\/ (Pas de prescription de pierre depuis le Mac[^\n]*)/, 'la phrase sur la prescription');

  // Mes soins enregistrés
  const soins = entre(vue, 'struct MesSoinsEpuisementMac', '// MARK: - Pierres', 'Mes soins enregistrés');
  const vide = chaineSwift(un(soins, new RegExp(String.raw`Text\(${CH}\)\.foregroundStyle\(\.secondary\)`), 'la liste vide'));
  exige(soins, 'le résumé d\'un soin', ['pierre\\(p.pierres.count > 1 ? "s" : "") · \\(p.energies.permanentes.count) + '
    + '\\(p.energies.temporaires.count) énergies · \\(remplies.isEmpty ? "aucune génération remplie"']);
  const resume = '2 pierres · 3 + 1 énergies · G1, G3';
  const rappeler = chaineSwift(un(soins, new RegExp(String.raw`confirmationDialog\(${CH}`), 'la question de rappel'));
  const boutonRappel = chaineSwift(un(soins, new RegExp(String.raw`Button\(${CH}\) \{\s*\n\s*session\.restaurer`), 'le bouton de rappel'));
  const messageRappel = chaineSwift(un(soins, new RegExp(String.raw`message: \{ _ in\s*\n\s*Text\(${CH}\)`), 'le message de rappel'));
  exige(soins, 'Mes soins enregistrés', ['Text("à l\'écran")', '"aucune génération remplie"']);
  const relit = un(seance, /\/\/\/ (Ce que « Mes soins enregistrés » relit[^\n]*)/, 'ce que la liste relit');
  const libelleSoin = un(seance, /consultante_label: "([^"]+)"/, 'le libellé du soin');
  const enregistre = chaineSwift(un(seance, /transferStatus = "(✓ Séance enregistrée[^"]*)"/, 'le message d\'enregistrement'))
    .replace(/\\\(bilan\)/, 'N générations validées');
  const misAJour = chaineSwift(un(seance, /transferStatus = "(✓ Soin mis à jour[^"]*)"/, 'le message de mise à jour'))
    .replace(/\\\(bilan\)/, 'N générations validées');
  const sansSession = chaineSwift(un(seance, /transferStatus = "(⚠ Session absente[^"]*)"/, 'le message sans session'));
  const uneSeule = un(seance, /\/\/\/ (Une seule séance pour la vie de l'app[^\n]*)/, 'la séance unique');

  const entrees = [
    { cle: `La fenêtre « ${titre} » (Clé électro Mac, outil Épuisement) — comment lire`, genre: 'usage',
      texte: `Dans la Clé électro Mac, l'outil « Épuisement » de la colonne de droite ouvre la fenêtre « ${titre} » : l'écran `
        + 'Épuisement de l\'iPhone porté sur Mac. De haut en bas : les trois lignes '
        + `${lignes.map((l) => `« ${l} »`).join(', ')} ; le bandeau du soin rappelé ; le bloc « ${blocTitre} » `
        + '(colonnes PERMANENTES et TEMPORAIRES, compteur « validées ») ; le « méridien dominant » ; le Fork galactique ; '
        + `les générations G1, G2… et « + Génération » ; enfin « ${enregistrer} » (ou « ${mettreAJour} » quand un soin `
        + 'rappelé est à l\'écran).',
      parties: [...lignes.map((l) => `« ${l} »`), ...ordre.map(([, nom]) => nom)],
      la_seance: uneSeule,
      voir_aussi: 'dans ce savoir, la fiche d\'une génération (ST3) et les pierres de la séance (ST3) ; le savoir cent_dix_hz '
        + `pour « ${lignes[1]} »` },
    { cle: `Énergies parasitaires dans la fenêtre — « ${blocTitre} »`, genre: 'bloc de la fenêtre',
      texte: 'Deux colonnes, PERMANENTES et TEMPORAIRES (avec leur nombre). « Ajouter une énergie » ouvre la liste de la '
        + 'colonne ; chaque énergie choisie s\'empile : la dernière ajoutée en haut, sous le bouton, toutes visibles. À '
        + 'droite du titre, « validées » compte les générations validées sur toutes les générations (« 2/3 »).',
      la_pile_selon_patrick: `Patrick, 10.11 : « ${pile} »` },
    { cle: 'Les générations G1, G2… de la fenêtre Épuisement', genre: 'les générations',
      texte: 'La séance commence avec G1 ; « + Génération » ajoute la suivante (le plus grand numéro + 1). Fermée, la ligne '
        + 'd\'une génération montre G<n> (pastille verte quand elle est validée), « Ab: <besoin> » et « Vi: <besoin> », les '
        + 'méridiens posés et « Gu ×<nombre> ». Dépliée, elle ouvre sa fiche. « Validée ✓ » la compte dans « validées », et '
        + 'seules les générations validées font le méridien dominant.',
      fiche_depliee: champsFiche,
      choix: 'un besoin pour l\'Abuseur et un pour la Victime (roue des besoins, « — Effacer ») ; une ouverture temporaire et '
        + 'une permanente (« — Aucune — », « Réinitialiser ») ; plusieurs Phases, Gu, Méridiens et Statuts',
      gu_offerts: `Les Gu offerts suivent le stade de la personne connectée (voir « Épuisement — Gu de la génération ») ; `
        + `stade illisible → ceux de ST${guInconnu} (« ${guCommentaire} »).`,
      meridien_dominant: 'le méridien qui revient le plus souvent dans les générations validées, affiché « SP ×3 » avec '
        + '« méridien dominant » dessous',
      generation_remplie: `une génération compte comme remplie dès qu'un de ces champs est posé : ${remplie.join(', ')}` },
    { cle: 'Fork galactique (fenêtre Épuisement)', genre: 'bloc de la fenêtre',
      texte: 'Un cadre crème : « Code séphirothique principal » (champ, exemple « ' + exemple.replace(/^Ex:\s*/, '')
        + ' ») et « 5 codes secondaires » à déplier (« Code 1 » à « Code 5 »). Les codes restent mémorisés sur l\'appareil.',
      champs: forkTextes.filter((t) => !t.startsWith('Ex:')).map((t) => (t === 'Code …' ? 'Code 1 à Code 5' : t)) },
    { cle: 'Feuille « Pierres » de la fenêtre — dosage et pierres posées', genre: 'feuille de la fenêtre',
      texte: 'En tête, la charge de la séance (« Charge modérée », sévère ou critique) et le nombre de pierres sélectionnées ; '
        + 'puis les 8 pierres en grille. « + » pose une pierre ; son nom, souligné, déplie sa fiche (« Contexte SVLBH », '
        + '« Usage en accompagnement »). Une pierre posée montre « volume unité · minutes + jours » et son dosage. Sous la '
        + 'grille, « Pierres posées » : une case à cocher par pierre, avec sa purification.',
      dosage: {
        Volume: `${vol[1]} à ${vol[2]}, en kg ou en t (par défaut 1 kg)`,
        Minutes: `${min[1]} à ${min[2]} min, par pas de ${min[3]} (par défaut ${minDefaut} min)`,
        Jours: `+${jrs[1]} à +${jrs[2]} j (par défaut la durée de la pierre)` },
      prescription: sansPrescription.replace(/ : l'hôte des rappels vit dans le cœur Priv, pas dans le socle\.?$/,
        ' : les rappels de pierre vivent dans les apps Priv.') },
    { cle: `« ${lignes[2]} » et l'enregistrement de la séance`, genre: 'soins enregistrés',
      texte: `« ${enregistrer} » enregistre la séance comme un soin « ${libelleSoin} » sur le compte de la personne `
        + `(« ${enregistre} ») ; sans connexion : « ${sansSession} ». « ${lignes[2]} » liste ses soins, le plus récent `
        + `d'abord — ${relit.replace(/^Ce que « Mes soins enregistrés » relit : /, '').replace(/\.$/, '')}. Chaque ligne `
        + `dit la date du soin en toutes lettres et ce qu'il contient (par exemple « ${resume} », ou « aucune génération remplie ») ; « à l'écran » marque `
        + `le soin affiché. Un clic demande « ${rappeler} » ; « ${boutonRappel} » le rappelle (« ${messageRappel} »).`,
      liste_vide: vide,
      bandeau_du_soin_rappele: bandeau, bouton_du_bandeau: nouveau,
      mise_a_jour: `« ${mettreAJour} » → « ${misAJour} » ; « ${nouveau} » détache l'écran : l'enregistrement suivant crée un `
        + 'nouveau soin.' },
  ];
  return version('epuisementVue', `La fenêtre « ${titre} » : ses parties, les générations, le Fork, les pierres, les soins`, entrees);
}

// La fiche d'une génération, dans l'onglet Épuisement : ce qu'on y pose à côté des énergies parasitaires.
function ficheGenerationEpuisement() {
  const sw = lire('epuisement'), reg = lire('guRegistre'), portes = lire('portes');
  const tableauTexte = (re, src) => { const m = src.match(re); if (!m) throw new Error(`Épuisement : ${re} introuvable`);
    return [...m[1].matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((x) => chaineSwift(x[1])); };
  const enumBloc = (nom) => { const m = sw.match(new RegExp(`enum ${nom}\\b[^{]*\\{([^]*?)\\n\\}`)); if (!m) throw new Error(`enum ${nom}`); return m[1]; };
  const phase = enumBloc('Phase');
  const phases = tableauTexte(/var label: String \{ \[([^\]]+)\]/, phase);
  const couleursPh = tableauTexte(/var color: String \{ \[([^\]]+)\]/, phase);
  const statut = enumBloc('Statut');
  const codes = statut.match(/case ([A-Z, ]+)\n/)[1].split(',').map((x) => x.trim());
  const libelles = tableauTexte(/var label: String \{ \[([^\]]+)\]/, statut);
  const observes = sw.match(/observed: \[Meridian\] = \[([^\]]+)\]/)[1].split(',').map((x) => x.trim().replace(/^\./, ''));
  const roue = [...sw.matchAll(/RoueCategory\(id: "(\w+)", label: "([^"]+)", items: \[([^\]]+)\]\)/g)]
    .map((m) => ({ categorie: m[2], besoins: [...m[3].matchAll(/"([^"]+)"/g)].map((x) => x[1]) }));
  const gu = tableauTexte(/public let GU_TYPES = \[([^\]]+)\]/, reg);
  const seuils = Object.fromEntries([...(reg.match(/GU_TYPES_SEUILS: \[String: Int\] = \[([^\]]+)\]/)?.[1] ?? '')
    .matchAll(/"([^"]+)":\s*(\d+)/g)].map((m) => [m[1], Number(m[2])]));
  if (phases.length !== 4 || codes.length !== libelles.length || !roue.length || gu.length < 15 || !observes.length)
    throw new Error('Épuisement : fiche de génération illisible');
  const ouvertures = appelsSwift(portes, 'PorteEnergetique').filter((p) => p.nom)
    .map((p) => `${p.isPermanent ? 'permanente' : 'temporaire'} ${p.numero}. ${p.nom}${p.point ? ` (${p.point})` : ''} — ${p.condition} — ${p.statut}`);
  const guSt2 = gu.filter((g) => (seuils[g] ?? 2) <= 2), guSt5 = gu.filter((g) => (seuils[g] ?? 2) >= 5);
  return [
    { cle: 'Épuisement — la fiche d\'une génération', genre: 'usage',
      texte: 'Dans l\'onglet Épuisement, chaque génération (G1, G2…) a sa fiche : Abuseur et Victime (un besoin de la roue '
        + 'des besoins pour chacun), les ouvertures temporaires et permanentes, les Phases, les Gu, les méridiens observés et '
        + 'le Statut ; « Validée ✓ » la compte dans « validées ». Les énergies parasitaires (permanentes, temporaires) se '
        + 'posent à part, pour la séance.',
      champs: ['Abuseur', 'Victime', 'Ouvertures Temporaires', 'Ouvertures Permanentes', 'Phases', 'Gu (bloc titré « Gui 鬼 » dans l\'onglet)', 'Méridiens', 'Statut'] },
    { cle: 'Épuisement — Phases', genre: 'menu de la fiche de génération', choix: 'plusieurs',
      phases: phases.map((p, i) => `${p} (${couleursPh[i]})`) },
    // « plusieurs » : l'iPhone (EpuisementDeChView) et la Clé électro Mac posent et retirent chaque statut à part
    // (g.statuts est un ensemble) — le savoir du 06.12 disait « un » (corrigé le 14.12).
    { cle: 'Épuisement — Statut de la génération', genre: 'menu de la fiche de génération', choix: 'plusieurs',
      statuts: codes.map((c, i) => `${c} = ${libelles[i]}`) },
    { cle: 'Épuisement — Ouvertures temporaires et permanentes', genre: 'menu de la fiche de génération',
      choix: 'une ouverture temporaire et une permanente', ouvertures,
      voir_aussi: 'savoir hdom_phantom (portes énergétiques d\'entrée, même source)' },
    { cle: 'Épuisement — Gu de la génération', genre: 'menu de la fiche de génération', choix: 'plusieurs',
      titre_dans_l_onglet: 'Gui 鬼', registre: gu,
      seuil: `${guSt2.length} types dès ST2 ; ${gu.length} à partir de ST5 (${guSt5.join(', ')}) — DEC Patrick 12.08 : « la liste des Gu est différente selon que l'on soit ST2+ ou ST5+ — il faut deux listes »` },
    { cle: 'Épuisement — Méridiens observés', genre: 'menu de la fiche de génération', choix: 'plusieurs', meridiens: observes },
    { cle: 'Épuisement — Abuseur et Victime (roue des besoins)', genre: 'menu de la fiche de génération',
      choix: 'un besoin pour l\'Abuseur, un pour la Victime', roue },
  ];
}

// ── EnePar : le bouton de DiGiSha qui reprend un soin Épuisement enregistré (socle, carte 990fb745) ───────────────────
// Tout est lu dans le code : les mots de Patrick (en-tête du fichier), la feuille, la ligne ⟦EnePar : …⟧ et son exemple
// (le soin de référence des tests du socle), ce que la Clé électro lit en base, et les codes du soin enregistré nommés
// par les catalogues du socle. Un texte qui change casse l'extraction : on relit le code avant de réécrire le savoir.
function enepar() {
  const quoi = 'EnePar';
  const sw = lire('enepar'), tests = lire('eneparTests'), vue = lire('eneparVue'), reprise = lire('eneparReprise');
  const cle = lire('eneparCle'), epu = lire('epuisement'), portes = lire('portes'), pierres = lire('pierres');
  const un = (code, re, nom) => { const m = code.match(re); if (!m) throw new Error(`${quoi} : ${nom} introuvable`); return m[1]; };
  const exige = (code, ou, textes) => {
    for (const t of textes) if (!code.includes(t)) throw new Error(`${quoi} : ${ou} ne dit plus « ${t} »`);
  };
  const entre = (code, debut, fin, nom) => {
    const d = code.indexOf(debut), f = d < 0 ? -1 : code.indexOf(fin, d + debut.length);
    if (d < 0 || f < 0) throw new Error(`${quoi} : ${nom} introuvable`);
    return code.slice(d + debut.length, f);
  };
  // des littéraux Swift collés par « + » font une chaîne ; une virgule hors littéral sépare deux éléments
  const litteraux = (bloc) => {
    const sortie = [];
    let cur = null;
    for (const m of bloc.matchAll(/"((?:[^"\\]|\\.)*)"|(,)/g)) {
      if (m[2]) { if (cur !== null) sortie.push(cur); cur = null; } else cur = (cur ?? '') + chaineSwift(m[1]);
    }
    if (cur !== null) sortie.push(cur);
    return sortie;
  };
  const chaines = (bloc) => [...bloc.matchAll(/"([^"]+)"/g)].map((m) => m[1]);

  // les mots de Patrick, tels que l'en-tête du fichier les cite
  const entete = sw.slice(0, sw.indexOf('\nimport SwiftUI')).split('\n').map((l) => l.replace(/^\/\/ ?/, '')).join(' ')
    .replace(/\s+/g, ' ');
  const mots = [...entete.matchAll(/Patrick, (14\.12\.2026[^:«]*?) : « ([^»]+?) »/g)].map((m) => `${m[1].trim()} : « ${m[2].trim()} »`);
  if (mots.length !== 2) throw new Error(`${quoi} : ${mots.length} paroles de Patrick dans l'en-tête au lieu de 2`);

  const titre = un(sw, /static let titre = "([^"]+)"/, 'le nom du bouton');
  const titreFeuille = un(sw, /static let titreFeuille = "([^"]+)"/, 'le titre de la feuille');
  const vide = un(sw, /static let vide = "([^"]+)"/, 'le texte d\'une liste vide');
  const iCle = vue.indexOf('etiquette("Clé", "paintpalette")'), iEne = vue.indexOf('etiquette(SVLBHEnePar.titre, "ant")');
  if (iCle < 0 || iEne < iCle) throw new Error(`${quoi} : le bouton n'est plus après « Clé » sous la saisie`);
  // 17.12.2026 : socle e1b4ad7 (carte 10badf26) écrit la saisie par poserSaisie(…), qui pose aussi le curseur à la fin ;
  // l'énergie se nomme toujours en tête de la saisie, une seule fois — le savoir ne change pas.
  exige(vue, 'la reprise', ['if backend.offreEnePar {',
    'if !input.contains(m) { poserSaisie(input.isEmpty ? m + "\\n" : m + "\\n" + input) }']);
  exige(reprise, 'le bandeau', ['"Tu poursuis : « %@ » du %02d.%02d"']);

  // ce que la Clé électro lit en base
  const lecture = entre(cle, 'l.soinsEnePar = {', 'l.blocagesSuppressionFiches', 'la lecture de mes soins');
  exige(lecture, 'la lecture de mes soins', ['rpc("mes_alias")', 'from("decodages_v0")', '.order("created_at", ascending: false)']);
  const menu = un(lecture, /\.eq\("menu", value: "([^"]+)"\)/, 'le menu lu');
  const provenances = chaines(un(lecture, /\.in\("provenance", values: \[([^\]]+)\]\)/, 'les provenances lues'));
  const limite = Number(un(lecture, /\.limit\((\d+)\)/, 'le nombre de soins lus'));
  const iphone = un(sw, /case "priv1_de_ch": return "([^"]+)"/, 'l\'origine iPhone');

  // la feuille et la ligne
  exige(sw, 'la feuille', ['if let premier = g.first { ouvertes = [premier.id] }', 'Button("Annuler")',
    'Text("\\(g.soins.count)")', '"soin sans date"', '"aucune génération"', 'TimeZone(identifier: "Europe/Zurich")']);
  // 15.12.2026 (carte 3113f4bd) : le numéro de la ligne et de la feuille était la clé ; il devient le rang, ce que la
  // praticienne voit dans la liste. Les deux formes se lisent, et le savoir dit laquelle l'app écrit.
  const numeroEcrit = (quoiLu, gabarit) => {
    const forme = ['numero', 'rang'].filter((f) => sw.includes(gabarit(f)));
    if (forme.length !== 1) throw new Error(`${quoi} : ${quoiLu} ne porte plus ni la clé ni le rang de l'énergie`);
    return forme[0] === 'rang' ? 'rang' : 'clé';
  };
  const nLigne = numeroEcrit('la ligne', (f) => `let tete = "\\(e.nom) — \\(famille) n° \\(e.${f}) (\\(e.description), `
    + '\\(e.niveau)) · soin « \\(menu) » du \\(quand), \\(bilan)"');
  const nFeuille = numeroEcrit('la rangée de la feuille', (f) => `Text("\\(g.energie.${f}) · \\(g.energie.nom)")`);
  const dit = (n) => (n === 'rang' ? 'rang dans sa famille, la place que la praticienne voit dans la liste' : 'clé du catalogue');
  exige(sw, 'la ligne', [
    '"⟦EnePar : \\(texte', 'gens.filter { !$0.detail.isEmpty || $0.validee }', '"G\\(numero) \\(validee ? "validée" : "non validée")"',
    '"Fork galactique : "', '"Pierre : "', '"110 Hz · Duo : "', 'separator: " · "']);
  const ordre = chaines(entre(sw, 'public var detail: String {', 'public var ligne: String', 'le détail d\'une génération'))
    .filter((t) => / : $/.test(t)).map((t) => t.replace(/ : $/, ''));
  const champs = ordre.filter((t) => t !== 'Statuts').map((t) => (t === 'Statut' ? 'Statut (Statuts quand il y en a plusieurs)' : t));
  if (champs.length !== 8) throw new Error(`${quoi} : ${champs.length} champs dans une génération au lieu de 8`);

  // l'exemple : le soin de référence des tests du socle, recomposé et vérifié contre ce que les tests attendent
  const lignes = litteraux(entre(tests, 'XCTAssertEqual(s.lignesDetail, [', '])', 'les lignes de l\'exemple'));
  const prefixe = litteraux(entre(tests, 'm.hasPrefix(', '))', 'le début de l\'exemple')).join('');
  const suffixe = litteraux(entre(tests, 'm.hasSuffix(', '))', 'la fin de l\'exemple')).join('');
  const nb = Number(un(tests, /m\.components\(separatedBy: "\\n"\)\.count, (\d+)\)/, 'le nombre de lignes de l\'exemple'));
  const exemple = `${prefixe.split('\n')[0]}\n${lignes.join('\n')}⟧`;
  if (!exemple.startsWith(prefixe) || !exemple.endsWith(suffixe) || exemple.split('\n').length !== nb)
    throw new Error(`${quoi} : l'exemple des tests ne se recompose plus`);
  const quandEx = un(tests, /XCTAssertEqual\(s\.quand, "([^"]+)"\)/, 'la date de l\'exemple');
  const bilanEx = un(tests, /XCTAssertEqual\(s\.bilan, "([^"]+)"\)/, 'le bilan de l\'exemple');
  const bandeauEx = un(tests, /XCTAssertEqual\(r\.bandeau, "([^"]+)"\)/, 'le bandeau de l\'exemple');
  const inconnu = un(tests, /XCTAssertEqual\(g\.ligne, "([^"]+)"\)/, 'la ligne d\'un code inconnu');

  // les codes du soin enregistré, nommés par les catalogues du socle
  exige(sw, 'la lecture du soin', ['p["generations"]', 'g["validated"]', 'g["gu"]', 'g["phases"]', 'g["victime"]',
    'g["abuseur"]', 'g["meridiens"]', 'g["porteTemp"]', 'g["portePerm"]', 'g["statuts"]', 'p["fork"]', 'f["principal"]',
    'f["secondaires"]', 'p["pierres"]', 'x["unit"]', 'x["duration_min"]', 'x["duration_days"]', 'p["duo110"]',
    'd["battement"]', 'p["energies"]']);
  const phase = un(epu, /enum Phase\b[^{]*\{([^]*?)\n\}/, 'enum Phase');
  const phases = chaines(un(phase, /var label: String \{ \[([^\]]+)\]/, 'les phases')).map((p, i) => `${i} = ${p}`);
  const statut = un(epu, /enum Statut\b[^{]*\{([^]*?)\n\}/, 'enum Statut');
  const libStatuts = chaines(un(statut, /var label: String \{ \[([^\]]+)\]/, 'les statuts'));
  const codesStatuts = chaines(un(statut, /\]\[\[([^\]]+)\]\.firstIndex/, 'les codes de statut'));
  const roue = [...epu.matchAll(/RoueCategory\(id: "(\w+)", label: "([^"]+)"/g)].map((m) => `${m[1]} = ${m[2]}`);
  const iT = portes.indexOf('static let temporaires'), iP = portes.indexOf('static let permanentes');
  if (iT < 0 || iP < iT) throw new Error(`${quoi} : portes temporaires et permanentes introuvables`);
  const nommer = (p) => `${p.numero}. ${p.nom}${p.point ? ` (${p.point})` : ''}`;
  const portesT = appelsSwift(portes, 'PorteEnergetique', iT, iP).filter((p) => p.nom).map(nommer);
  const portesP = appelsSwift(portes, 'PorteEnergetique', iP).filter((p) => p.nom).map(nommer);
  const idsPierres = [...pierres.matchAll(/PierreSpec\(id:"(\w+)", nom:"([^"]+)"/g)].map((m) => `${m[1]} = ${m[2]}`);
  if (phases.length !== 4 || libStatuts.length !== codesStatuts.length || roue.length < 5 || !portesT.length
      || !portesP.length || idsPierres.length !== 8) throw new Error(`${quoi} : un catalogue du socle est illisible`);
  for (const t of ['3. Porte de la Nuque (GV16)', '1. Porte du Sacrum (GV4)']) {
    if (!portesT.concat(portesP).includes(t)) throw new Error(`${quoi} : la porte « ${t} » de l'exemple n'est plus au catalogue`);
  }

  const entrees = [
    { cle: 'EnePar — ce que c\'est', genre: 'usage',
      texte: `« ${titre} » est un bouton sous la saisie de DiGiSha, juste après « Clé ». Il ouvre la feuille « ${titreFeuille} » : `
        + 'les énergies parasitaires de mes soins Épuisement enregistrés. Toucher un soin : DiGiSha poursuit ce soin, et une '
        + 'ligne ⟦EnePar : …⟧ entre en tête de la saisie ; elle nomme l\'énergie, puis tout ce qui est coché. Rien n\'est '
        + 'écrit en base.',
      mots_de_patrick: mots,
      ou: 'la Clé électro, la seule app qui donne mes soins à DiGiSha (le bouton n\'apparaît que là) ; elle s\'ouvre à partir de ST4',
      a_lire: 'Une ligne ⟦EnePar : …⟧ en tête d\'un message, c\'est ce que la personne a coché dans ce soin, nommé. Le soin '
        + 'que tu poursuis est le même soin, tel qu\'enregistré : des numéros et des codes (voir « EnePar — les codes du soin '
        + 'enregistré »). Pars de ce qui est coché ; ne lui redemande pas ce qui y est déjà.' },
    { cle: `EnePar — la feuille « ${titreFeuille} »`, genre: 'la liste',
      lit: `mes soins « ${menu} » enregistrés, venus de ${provenances.join(' et ')}, de tous mes comptes, les ${limite} plus récents`,
      range: 'par énergie parasitaire du catalogue (les permanentes puis les temporaires de chaque soin). L\'énergie soignée '
        + 'le plus récemment vient en tête, ouverte ; à date égale, l\'ordre du catalogue. Un numéro inconnu est écarté.',
      une_energie: `« numéro · nom » (le numéro : ${dit(nFeuille)}), puis « Temporaire » ou « Permanente » · sa description, `
        + 'et le nombre de soins qui la portent',
      un_soin: [`le jour et l'heure de Zurich : « ${quandEx} » (« soin sans date » sinon)`,
        `le bilan : « ${bilanEx} » (« aucune génération » sinon)`,
        `« ${iphone} » quand le soin vient de Priv-1 de-CH (provenance priv1_de_ch)`,
        'puis tout ce qui est coché, les mêmes lignes que dans ⟦EnePar : …⟧ (sans la première)'],
      vide },
    { cle: 'EnePar — toucher un soin', genre: 'geste',
      texte: 'DiGiSha poursuit ce soin : c\'est la reprise d\'un décodage, le serveur lit le soin enregistré, et l\'écran dit '
        + `« ${bandeauEx} ». La ligne ⟦EnePar : …⟧ entre en tête de la saisie, une seule fois ; on écrit sa question `
        + 'après, puis on envoie. Rien n\'est écrit en base.' },
    { cle: 'EnePar — la ligne ⟦EnePar : …⟧', genre: 'la marque',
      forme: [`1re ligne : « <énergie> — <permanente|temporaire> n° <${dit(nLigne)}> (<description>, <niveau>) · soin `
        + '« <menu> » du <jour et heure>, <bilan> »',
      'puis une ligne par génération : « G<n> validée — … » ou « G<n> non validée — … » ; une génération non validée où '
        + 'rien n\'est coché est tue',
      `dans une génération, dans cet ordre, séparés par « · » : ${champs.join(', ')}`,
      'puis « Fork galactique : principal <code> · secondaires <codes> »',
      'puis une ligne par pierre : « Pierre : <nom> — <volume> <unité>, <minutes> min, <jours> jours, validée|non validée »',
      'puis « 110 Hz · Duo : féminin <Hz>, masculin <Hz>, battement <Hz> »'],
      nommes_par: 'les catalogues du socle : énergies parasitaires, phases, statuts, roue des besoins (Victime et Abuseur : '
        + '« besoin (catégorie) »), portes énergétiques (« numéro. nom (point) »), pierres. Un code inconnu reste tel quel : '
        + `« ${inconnu} ».`,
      pourquoi: mots[1],
      note: 'les crochets ⟦ ⟧ sont retirés du contenu' },
    { cle: 'EnePar — exemple de ligne', genre: 'exemple',
      source: 'le soin de référence des tests du socle (DiGiShaEneParTests.swift)', ligne: exemple },
    { cle: 'EnePar — les codes du soin enregistré', genre: 'lecture du soin poursuivi',
      texte: 'Le soin que DiGiSha poursuit arrive tel qu\'enregistré : des numéros et des codes. Les voici, nommés comme la '
        + 'ligne ⟦EnePar : …⟧ les nomme.',
      energies: 'energies.permanentes, energies.temporaires : les CLÉS du catalogue, jamais le rang ; dans le savoir '
        + '« energies_parasitaires », cherche l\'identifiant « permanent-<clé> » ou « temporary-<clé> ». Une clé est égale '
        + 'au rang de son énergie, sauf : '
        + (catalogueEnergies().deplacees.length ? catalogueEnergies().deplacees.join(' ; ') : 'aucune aujourd\'hui'),
      generations: 'generations[] : id = numéro de la génération, validated, gu, phases, victime, abuseur, meridiens, porteTemp, '
        + 'portePerm, statuts',
      phases,
      statuts: codesStatuts.map((c, i) => `${c} = ${libStatuts[i]}`),
      victime_et_abuseur: '« catégorie|besoin » de la roue des besoins : « s|Écoute » = Écoute (Sécurité / Paix)',
      roue_des_besoins: roue,
      portes_temporaires: portesT,
      portes_permanentes: portesP,
      fork: 'fork.principal, fork.secondaires : les codes du Fork galactique',
      pierres: 'pierres[] : id, volume et unit, duration_min, duration_days, validated',
      ids_des_pierres: idsPierres,
      duo110: 'duo110.feminin.hz, duo110.masculin.hz, duo110.battement' },
  ];
  return {
    titre: 'EnePar — les énergies parasitaires de mes soins Épuisement, reprises dans DiGiSha',
    description: 'Le bouton « EnePar » sous la saisie de DiGiSha, après « Clé » (Clé électro, dès ST4) : la liste des énergies '
      + 'parasitaires de mes soins Épuisement enregistrés, et la ligne ⟦EnePar : …⟧ qui part en tête du message quand on '
      + 'touche un soin — l\'énergie nommée, puis tout ce qui est coché, génération par génération (Gu, Phases, Victime, '
      + 'Abuseur, méridiens, portes, statuts), le Fork galactique, les pierres, le 110 Hz · Duo. Quand un message commence '
      + 'par ⟦EnePar : …⟧, cherche ici comment la lire, et les codes du soin enregistré que tu poursuis (phase 1, statut '
      + '« A », « s|Écoute », porte 3).',
    versions: [version('enepar', 'EnePar — la feuille, la ligne ⟦EnePar : …⟧, les codes du soin enregistré', entrees)],
  };
}

// ── Libération PN : l'écran de l'onglet — trois niveaux, la forme du niveau 2, la phrase du fond (carte 9f3f3fc5) ──────
// Tout est lu dans le code ; un texte qui change ou disparaît fait échouer l'extraction au lieu d'être deviné.
function liberationPN() {
  const quoi = 'Libération PN';
  const sw = lire('libPN'), onglets = lire('libPNOnglets'), android = lire('libPNAndroid');
  const androidOnglet = lire('libPNAndroidOnglet'), chrono = lire('libPNChronoFu');
  const un = (code, re, nom) => { const m = code.match(re); if (!m) throw new Error(`${quoi} : ${nom} introuvable`); return m[1]; };
  const exige = (code, ou, textes) => {
    for (const t of textes) if (!code.includes(t)) throw new Error(`${quoi} : ${ou} ne dit plus « ${t} »`);
  };
  // les commentaires du fichier, en une ligne : c'est là que les mots de Patrick sont cités
  const commentaires = (code) => code.split('\n').filter((l) => /^\s*\/\/\/? ?/.test(l))
    .map((l) => l.replace(/^\s*\/\/\/? ?/, '')).join(' ').replace(/\s+/g, ' ');
  const notes = commentaires(sw), notesOnglets = commentaires(onglets);
  const motsTrois = un(notes, /« (on construit sur cette vue 3 niveaux[^»]+?) »/, 'la demande des trois niveaux (13.12)');
  const motsN2 = un(notes, /« (pour le programme négatif niveau 2[^»]+?) »/, 'la demande du niveau 2 (14.12)');
  const motsFcd = un(notes, /le menu FCD \(« ([^»]+?) »\)/, 'le retrait du menu FCD');
  const motsFcb = un(notes, /sous le programme choisi \(« ([^»]+?) »\)/, 'le retrait des remarques FCB Tronc');
  const motsPolice = un(notes, /prend la police du titre \(« ([^»]+?) »\)/, 'la police du texte choisi');

  const titre = un(sw, /\.navigationTitle\("([^"]+)"\)/, 'le titre de l\'écran');
  const niveaux = [...sw.matchAll(/Niveau\(numero: (\d+), cle: "([^"]+)", retrait: (\d+), fond: "([^"]+)"\)/g)]
    .map((m) => ({ numero: Number(m[1]), cle: m[2], retrait: Number(m[3]) }));
  if (niveaux.map((n) => n.numero).join() !== '1,2,3') throw new Error(`${quoi} : ${niveaux.length} niveaux au lieu de 1, 2, 3`);
  const remarque = chaineSwift(un(sw, /static let remarque = "((?:[^"\\]|\\.)+)"/, 'la remarque'));
  const reference = chaineSwift(un(sw, /static let reference = "((?:[^"\\]|\\.)+)"/, 'la référence'));
  exige(sw, 'la vue', ['DatasetPicker(title: "Programmes négatifs · niveau \\(n.numero)", resource: "programme_negatif"',
    'if n.numero == 2 {', 'NiveauDeuxPN(niveau: n)', 'Text("Niveau 2")', 'case .programme:',
    'DatasetPicker(title: "Programmes négatifs · niveau 2", resource: "programme_negatif"', 'case .dodecaedre, .icosaedre:',
    'Text("Choisir…")', 'Text("— Aucun —")', '— liste non chargée', 'Button("Fermer")',
    'case programme = 0, dodecaedre = 1, icosaedre = 2', '?? .programme', 'SVLBHSelectionsSuivies.ouvrir',
    'SVLBHSelectionsSuivies.choisi', 'positionBadge(selectedPos)', 'SANS le recopier ici', 'jamais en « voir comme »']);
  if (sw.includes('resource: "fcd_select"')) throw new Error(`${quoi} : le menu FCD est revenu dans l'écran`);
  const formes = ['programme', 'dodecaedre', 'icosaedre']
    .map((c, i) => ({ position: i, libelle: un(sw, new RegExp(`case \\.${c}: return "([^"]+)"`), `la forme ${c}`) }));
  const cleForme = un(sw, /static let cleSuivie = "([^"]+)"/, 'la clé de la forme');

  // qui voit l'onglet
  const pourToutes = un(notesOnglets, /« (on supprime cette condition pour tous) »/, 'la DEC du 04.11');
  const sansProgramme = un(notesOnglets, /« (NON cette consultante sans programme actif ne doit pas voir cet onglet) »/, 'la DEC du 07.12');
  exige(onglets, 'les onglets', ['private var showsLiberationNP: Bool { true }', 'showsLiberationNP && !socleSeul',
    'private var socleSeul: Bool { !isOwner && programmeActif != true }', 'label: "Libération PN"',
    'Valable pour Priv-1, Priv 2 de-CH et Priv 1 Mac']);

  // Android : la même forme du niveau 2, si son code la porte
  const formesAndroid = JSON.parse(un(android, /FORMES_NIVEAU_DEUX = (\[[^\]]+\])/, 'les formes Android').replace(/'/g, '"'));
  const androidPareil = formesAndroid.join() === formes.map((f) => f.libelle).join()
    && android.includes(`CLE_FORME_N2 = '${cleForme}'`) && androidOnglet.includes('FORMES_NIVEAU_DEUX')
    && !androidOnglet.includes('fcd_select');
  if (!androidPareil) throw new Error(`${quoi} : Android ne porte plus les mêmes trois formes — relire avant d'écrire le savoir`);
  // ChronoFu : sa propre copie de la page, plus ancienne
  const chronoFcd = chrono.includes('DatasetPicker(title: "FCD", resource: "fcd_select")');
  const chronoNiveaux = chrono.includes('programme_negatif_n2');

  const [f0, f1, f2] = formes.map((f) => f.libelle);
  const entrees = [
    { cle: 'Libération PN — l\'écran', genre: 'écran de l\'onglet Libération PN',
      titre_de_l_ecran: titre, onglet: 'Libération PN',
      demande_de_patrick: `13.12.2026, sur l'iPhone (Priv 2 de-CH) : « ${motsTrois} »`,
      texte: `L'onglet « Libération PN » ouvre l'écran « ${titre} » : trois zones de programmes négatifs l'une sous l'autre, `
        + 'chacune un peu moins large que la précédente (légèrement imbriquées), puis la phrase du fond. Les trois zones '
        + 'lisent le même catalogue des 120 programmes négatifs (savoir « programmes_negatifs ») ; le niveau 2 peut aussi '
        + `être un ${f1.toLowerCase()} ou un ${f2.toLowerCase()}.`,
      qui_le_voit: `toutes (DEC Patrick 04.11.2026 : « ${pourToutes} »), dans Priv-1, Priv 2 de-CH et Priv 1 Mac ; une `
        + `consultante sans programme actif ne le voit pas (DEC Patrick 07.12 : « ${sansProgramme} ») ; Patrick le voit toujours` },
    { cle: 'Libération PN — les trois niveaux', genre: 'écran de l\'onglet Libération PN',
      niveaux: niveaux.map((n) => `Niveau ${n.numero} : ${n.numero === 2
        ? `${f0} (la liste des 120), ${f1} ou ${f2}` : 'un programme négatif de la liste des 120'} — retrait ${n.retrait} pt `
        + `de chaque côté ; choix gardé sous « sel_${n.cle} »`),
      texte: 'Chaque niveau garde son propre choix. Le niveau 1 garde la clé d\'avant les niveaux (« sel_programme_negatif ») : '
        + 'le programme déjà choisi avant le 13.12.2026 y reste. Une zone sans choix dit « Choisir… » ; dans la liste, '
        + '« — Aucun — » retire le choix. Le numéro du programme choisi s\'affiche dans un carré vert, devant son texte.' },
    { cle: `Libération PN — niveau 2 : ${f0.toLowerCase()}, ${f1.toLowerCase()} ou ${f2.toLowerCase()}`,
      genre: 'écran de l\'onglet Libération PN',
      demande_de_patrick: `14.12.2026, sur l'iPhone (Priv 2 de-CH) : « ${motsN2} »`,
      formes: formes.map((f) => `${f.position} = ${f.libelle}`),
      texte: `La zone du niveau 2 choisit d'abord sa forme, dans un menu à droite de « Niveau 2 » : ${f0}, ${f1} ou ${f2}. `
        + `${f0} : la liste des 120, comme aux niveaux 1 et 3. ${f1} ou ${f2} : le nom de la forme, dans un cadre doré. `
        + `Le programme choisi au niveau 2 reste gardé quand la forme change : revenir à « ${f0} » le retrouve. La forme `
        + `suit la personne d'un appareil à l'autre (« sel_${cleForme} » : 0, 1 ou 2) ; une valeur inconnue revient à « ${f0} ».`,
      android: `même menu et mêmes trois formes dans le code de Priv-1 Android (${formesAndroid.join(', ')})` },
    { cle: 'Libération PN — la phrase du fond', genre: 'texte de l\'écran Libération PN',
      remarque, reference,
      texte: `Sous les trois niveaux, les mots de Patrick (13.12.2026), tels quels : « ${remarque} », puis la référence aux `
        + 'contractures.' },
    { cle: 'Libération PN — le choix suit la personne', genre: 'écran de l\'onglet Libération PN',
      texte: 'Chaque choix (les trois listes et la forme du niveau 2) est gardé sur l\'appareil et en base : la base dit ce '
        + 'qui a été choisi sur un autre appareil de la même personne. En « voir comme », l\'écran montre les choix de la '
        + 'personne observée sans les recopier, et rien ne part en base. Une liste qui ne se charge pas le dit dans son titre '
        + '(« — liste non chargée »).' },
    { cle: 'Libération PN — ce qui a été retiré le 13.12.2026', genre: 'écran de l\'onglet Libération PN',
      retire: [`le menu « FCD » (« ${motsFcd} »)`, `les remarques « FCB Tronc » sous le programme choisi (« ${motsFcb} »)`],
      change: `le texte du programme choisi prend la police du titre (« ${motsPolice} »)`,
      ailleurs: chronoFcd && !chronoNiveaux
        ? 'ChronoFu garde sa propre copie, plus ancienne, de la page : un seul menu « Programmes Négatifs » et le menu « FCD », '
          + 'sans les trois niveaux. Les 7 FCD restent dans le savoir « programmes_negatifs » (cherche « FCD 3 »).'
        : 'Les 7 FCD restent dans le savoir « programmes_negatifs » (cherche « FCD 3 »).' },
  ];
  return {
    titre: 'Libération PN — l\'écran : trois niveaux de programmes négatifs, le niveau 2 en dodécaèdre ou icosaèdre',
    description: `L'écran de l'onglet Libération PN (« ${titre} ») dans Priv-1, Priv 2 de-CH et Priv 1 Mac : trois niveaux `
      + `de programmes négatifs légèrement imbriqués ; au niveau 2, ${f0.toLowerCase()} (la liste des 120), ${f1.toLowerCase()} `
      + `ou ${f2.toLowerCase()} ; la phrase du fond (« ${remarque} ») ; ce qui a été retiré le 13.12.2026 (le menu FCD). `
      + 'Les 120 programmes eux-mêmes sont dans le savoir « programmes_negatifs ».',
    versions: [version('libPN', 'Libération PN — l\'écran, ses trois niveaux et la forme du niveau 2', entrees)],
  };
}

// ── Libération PN : les 120 programmes négatifs de défunts, 12 catégories de 10 ─────────────────────────────────────
function programmesNegatifs() {
  const d = JSON.parse(lire('pn'));
  // 13.12.2026 : le menu FCD a quitté l'onglet Libération PN de svlbh-demandes (savoir « liberation_pn ») ; ChronoFu le garde
  const fcdOnglet = lire('libPN').includes('resource: "fcd_select"');
  const fcdChrono = lire('libPNChronoFu').includes('DatasetPicker(title: "FCD", resource: "fcd_select")');
  const sans = (label, value) => label.replace(new RegExp(`^${value.replace('.', '\\.')}\\s+`), '');
  const fcb = (t) => (t ? t.replace(/^🌳\s*/, '') : undefined);
  const categories = [...new Map(d.map((p) => [p.categoryNum, p.category])).entries()];
  const usage = [{
    cle: 'Libération PN — comment lire', genre: 'usage',
    texte: 'Phase I — Libération hermétique des PN (programmes négatifs) de défunts. Le numéro « N.M » est le programme M '
      + 'de la catégorie N (12 catégories de 10, de 1.1 à 12.10) : « PN 3.4 » se cherche par sa clé « 3.4 ». Certains '
      + 'programmes portent la croyance de leur FCB Tronc. Dans l\'onglet Libération PN de Priv-1, Priv 2 de-CH et Priv 1 '
      + 'Mac, cette liste se choisit à trois niveaux, et le niveau 2 peut aussi être un dodécaèdre ou un icosaèdre : savoir '
      + '« liberation_pn ».' + (fcdChrono ? ' ChronoFu garde l\'ancienne page : la liste et, à côté, le menu « FCD ».' : ''),
  }];
  const parCategorie = categories.map(([n, c]) => ({
    cle: c, genre: 'catégorie de programmes négatifs',
    programmes: d.filter((p) => p.categoryNum === n).map((p) => p.label),
  }));
  const programmes = d.map((p) => ({
    cle: p.label, genre: 'programme négatif', numero: p.value, programme: sans(p.label, p.value), categorie: p.category,
    ...(p.relatedText ? { fcb: fcb(p.relatedText) } : {}),
  }));
  const fcd = JSON.parse(lire('fcd')).map((f) => ({ value: f.value, numero: Number(f.value.replace('fcd-', '')), croyance: f.label }));
  if (!fcd.length || fcd.some((f) => !f.numero)) throw new Error('FCD illisible');
  return {
    titre: 'Programmes négatifs de défunts — Libération PN',
    description: `Les ${d.length} programmes négatifs (PN) de défunts du menu de l'onglet Libération PN, en `
      + `${categories.length} catégories (${categories.map(([, c]) => c.replace(/ - .*/, '')).join(', ')}). `
      + 'Numéro « N.M » = programme M de la catégorie N : cherche « 3.4 ». Et les '
      + `${fcd.length} fausses croyances directrices du menu FCD (« L'amour n'est pas sûr »…) — cherche « FCD 3 ». `
      + 'L\'écran de l\'onglet (trois niveaux, dodécaèdre ou icosaèdre au niveau 2) est le savoir « liberation_pn ».',
    versions: [version('pn', `${d.length} programmes · ${categories.length} catégories`,
      [...usage, ...parCategorie, ...programmes]),
      version('fcd', `FCD — ${fcd.length} fausses croyances directrices`, [
        { cle: `FCD — les ${fcd.length} fausses croyances directrices`, genre: 'menu de l\'onglet Libération PN',
          sens: 'FCD = fausses croyances directrices (svlbh-core, SVLBHPhaseIDatasets : « FCD — 7 fausses croyances directrices »)',
          dans_l_app: fcdOnglet
            ? 'onglet Libération PN : le menu « FCD », à côté du menu « Programmes Négatifs » ; un choix gardé par personne'
            : 'retiré de l\'onglet Libération PN de Priv-1, Priv 2 de-CH et Priv 1 Mac le 13.12.2026 (savoir « liberation_pn »)'
              + (fcdChrono ? ' ; ChronoFu le garde, à côté du menu « Programmes Négatifs »' : ''),
          items: fcd.map((f) => `${f.numero}. ${f.croyance}`) },
        ...fcd.map((f) => ({ cle: `FCD ${f.numero} ${f.croyance}`, genre: 'fausse croyance directrice', numero: f.numero,
          croyance: f.croyance, valeur: f.value })),
      ])],
  };
}

// ── svlbh.com/110hz et /110hz/duo : le texte des deux pages, bloc par bloc, et ce que leurs instruments calculent ─────
function centDixHz() {
  const corps = (k) => lire(k).split('<body')[1].replace(/<(script|style|svg)[\s\S]*?<\/\1>/g, '');
  const js = (k) => [...lire(k).matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map((m) => m[1]).join('\n');
  // les balises de mise en forme disparaissent sans laisser d'espace ; les autres en laissent un — le texte reste mot pour mot
  const txt = (h) => (h ?? '').replace(/<\/?(b|strong|em|i|a|span)\b[^>]*>/g, '').replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&#39;|&rsquo;/g, "'").replace(/\s+/g, ' ').trim();
  const un = (h, re) => { const m = h.match(re); if (!m) throw new Error(`110hz : bloc introuvable ${re}`); return m[1]; };
  const num = (code, re) => Number(un(code, re));

  const b = corps('hz');
  const code = js('hz');
  const page = {
    cle: 'svlbh.com/110hz — la page', genre: 'page publique',
    titre: txt(un(b, /<h1>([\s\S]*?)<\/h1>/)), rubrique: txt(un(b, /class="eyebrow">([\s\S]*?)<\/span>/)),
    chapeau: txt(un(b, /<p class="lede">([\s\S]*?)<\/p>/)),
    ondes_cerebrales: txt(un(b, /<p class="bi-lede">([\s\S]*?)<\/p>/)),
    voir_aussi: txt(un(b, /<p class="duo-note">([\s\S]*?)<\/p>/)) + ' (svlbh.com/110hz/duo)',
    pied: txt(un(b, /<p class="sig">([\s\S]*?)<\/p>/)),
  };
  const ondes = [...b.matchAll(/<details>([\s\S]*?)<\/details>/g)].map(([, d]) => ({
    cle: `${txt(un(d, /class="w">([\s\S]*?)<\/span>/))} ${txt(un(d, /class="r">([\s\S]*?)<\/span>/))}`,
    genre: 'onde cérébrale (page 110 Hz)', etat: txt(un(d, /class="s">([\s\S]*?)<\/span>/)),
    texte: txt(un(d, /<p>([\s\S]*?)<\/p>/)),
    ecouter: [...d.matchAll(/<button[^>]*>([\s\S]*?)<\/button>/g)].map((m) => txt(m[1])),
  }));
  const etudes = [...b.matchAll(/<article class="study">([\s\S]*?)<\/article>/g)].map(([, a]) => {
    const h3 = txt(un(a, /<h3>([\s\S]*?)<\/h3>/));
    const apres = a.split('</h3>')[1];
    const liste = [...(apres.match(/<ul[\s\S]*?<\/ul>/)?.[0] ?? '').matchAll(/<li>([\s\S]*?)<\/li>/g)]
      .map((m) => m[1].split('</span>').map(txt).filter(Boolean).join(' : '));
    const chips = [...apres.matchAll(/<span class="chip[^"]*">([\s\S]*?)<\/span>/g)].map((m) => txt(m[1]));
    return {
      cle: h3, genre: 'étude publiée (page 110 Hz)', reference: txt(a.split('<h3>')[0]),
      texte: [...apres.replace(/<ul[\s\S]*?<\/ul>/g, '').matchAll(/<p[^>]*>([\s\S]*?)<\/p>/g)].map((m) => txt(m[1])),
      ...(liste.length ? { faits: liste } : {}), ...(chips.length ? { chambres: chips } : {}),
    };
  });
  const garde = { cle: 'À garder en tête — page 110 Hz', genre: 'mise en garde de la page',
    texte: txt(un(b, /class="caveat">[\s\S]*?<p>([\s\S]*?)<\/p>/)) };
  const sources = { cle: 'Sources — page 110 Hz', genre: 'sources',
    liste: [...un(b, /<div class="src">([\s\S]*?)<\/div>/).matchAll(/<a href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/g)]
      .map((m) => `${txt(m[2])} ${m[1]}`) };
  const PEAK = num(code, /var PEAK = ([\d.]+)/), SIGMA = num(code, /var SIGMA = ([\d.]+)/);
  const hemi = un(code, /function hemisphere\(match\) \{ return ([^;]+);/);
  const temporal = un(code, /function temporalDrop\(match\) \{ return ([^;]+);/);
  const instrument = {
    cle: "L'instrument 110 Hz — ce qu'il calcule", genre: 'instrument de la page',
    bourdon: `potentiomètre de 90 à 130 Hz, pas de 0,01 Hz, point de résonance ${PEAK} Hz ; volume`,
    binaural: txt(un(b, /class="bin-hint">([\s\S]*?)<\/p>/)),
    binaural_presets: [...b.matchAll(/class="bin-preset"[^>]*>([\s\S]*?)<\/button>/g)].map((m) => txt(m[1])),
    bandes: (() => {
      const seuils = [...un(code, /function bandName\(d\) \{ return ([^;]+);/).matchAll(/d < (\d+) \? '([^']+)'|: '([^']+)'$/g)];
      let bas = 0.5;
      return seuils.map((m) => { const t = m[1] ? `${m[2]} ${String(bas).replace('.', ',')}–${m[1]} Hz` : `${m[3]} ≥ ${bas} Hz`; bas = m[1] ? Number(m[1]) : bas; return t; }).join(' · ');
    })(),
    modele: `concordance de résonance = exp(−(f − ${PEAK})² / (2 × ${SIGMA}²)) — 100 % à ${PEAK} Hz ; hémisphère = ${hemi.replace('match', 'concordance')} `
      + '(> 0,12 : Gauche · < −0,12 : Droit · entre les deux : Équilibre) ; aire temporale gauche = '
      + `${temporal.replace('match', 'concordance')} ; longueur d'onde λ = 343 ÷ f (onde stationnaire d'une chambre à couloir, « RÉSONANCE — ventres `
      + 'stables aux parois » au-dessus de 85 % de concordance)',
    nature: "modèle illustratif écrit dans la page (il met en scène les études, il ne mesure rien)",
  };

  const d = corps('hzDuo');
  const cd = js('hzDuo');
  const gens = [...cd.matchAll(/makeInstrument\('gen\w', [^,]+, \{ name: '([^']+)', freq: ([\d.]+), delta: ([\d.]+) \}\)/g)]
    .map((m) => `${m[1]} : ${m[2]} Hz au départ, Δ binaural ${m[3]} Hz`);
  const presetsDuo = [...cd.matchAll(/class="bin-preset"[^>]*>([^<]*)<\/button>/g)].map((m) => txt(m[1]));
  if (!presetsDuo.length) throw new Error('110hz/duo : préréglages binauraux introuvables');
  const etats = [...un(cd, /beatState\.textContent = ([\s\S]*?);\n/).matchAll(/(d < [\d.]+)?\s*\?\s*'([^']+)'|:\s*'([^']+)'/g)]
    .map((m) => (m[2] ? `${(m[1] ?? '').replace('d <', 'écart <')}${m[1] ? ' Hz' : ''} ${m[2]}` : `sinon ${m[3]}`).trim());
  const duo = {
    cle: 'svlbh.com/110hz/duo — Une résonance ou deux ?', genre: 'page publique (outil praticien)',
    titre: txt(un(d, /<h1>([\s\S]*?)<\/h1>/)), rubrique: txt(un(d, /class="eyebrow">([\s\S]*?)<\/span>/)),
    chapeau: txt(un(d, /<p class="lede">([\s\S]*?)<\/p>/)),
    generateurs: gens, chaque_generateur: 'le même instrument que la page mère : bourdon 90–130 Hz au pas de 0,01 Hz, '
      + `volume, module binaural (Δ de 0,5 à 100 Hz ; préréglages ${presetsDuo.join(', ')})`,
    battement: `Battement Féminin–Masculin = |fF − fM| ; ${etats.join(' ; ')}`,
    ecoute: txt(un(d, /<p class="beat-note">([\s\S]*?)<\/p>/)),
    a_garder_en_tete: txt(un(d, /class="caveat">[\s\S]*?<p>([\s\S]*?)<\/p>/)),
  };
  return {
    titre: '110 Hz — chambres résonantes, bascule des hémisphères, instrument duo (svlbh.com)',
    description: 'Les deux pages publiques svlbh.com/110hz et /110hz/duo : les chambres mégalithiques qui résonnent à '
      + '95–120 Hz (Newgrange 110 Hz, Jahn 1996), la bascule des hémisphères à 110 Hz seulement (Cook 2008), les cinq '
      + 'ondes cérébrales et leurs battements binauraux (delta, thêta, alpha, bêta, gamma ; Schumann 7,83 Hz), ce que '
      + "calcule l'instrument, et l'instrument duo Féminin / Masculin (une résonance ou deux : le battement |fF − fM|).",
    versions: [version('hz', `2 pages · ${ondes.length} ondes · ${etudes.length} études`,
      [page, ...ondes, instrument, ...etudes, garde, sources, duo])],
  };
}

// ── Intégration des héritages transgénérationnels : « Comment savoir si vous avez une entité en vous » ──────────────
// 06.12.2026, Patrick : « je veux ajouter le savoir intégration des héritages transgénérationnels - symptômes localisé dans
// DiGiSha - Comment savoir si vous avez une entité en vous ». Ce savoir ne vit dans aucun dépôt : c'est le modèle
// d'auto-soin de la base (auto_soin_template, slug integration-heritages-transgenerationnels), lu tel quel par l'API REST
// avec la clé de service du poste (~/.claude/vlbh-credentials.md). Stade 3 : DiGiSha ne s'ouvre qu'à ST3 (Patrick, 06.12).
const BASE = 'https://qodnztqsawsofimbsfhb.supabase.co/rest/v1/';
async function lireBase(table, filtre) {
  const cle = readFileSync(join(homedir(), '.claude', 'vlbh-credentials.md'), 'utf8').match(/eyJ[A-Za-z0-9_.-]+/)?.[0];
  if (!cle) throw new Error('clé de la base introuvable dans ~/.claude/vlbh-credentials.md');
  const r = await fetch(`${BASE}${table}?${filtre}`, { headers: { apikey: cle, Authorization: `Bearer ${cle}` } });
  if (!r.ok) throw new Error(`${table} : HTTP ${r.status}`);
  return r.json();
}
const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
// Les fichiers d'un dossier d'un seau (12.12.2026 : les images d'un savoir, copiées par scripts/copier_images_savoir.py).
async function listerSeau(seau, dossier) {
  const cle = readFileSync(join(homedir(), '.claude', 'vlbh-credentials.md'), 'utf8').match(/eyJ[A-Za-z0-9_.-]+/)?.[0];
  const r = await fetch(`${BASE.replace('/rest/v1/', '/storage/v1/')}object/list/${seau}`, { method: 'POST',
    headers: { apikey: cle, Authorization: `Bearer ${cle}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ prefix: dossier, limit: 1000, sortBy: { column: 'name', order: 'asc' } }) });
  if (!r.ok) throw new Error(`${seau}/${dossier} : HTTP ${r.status}`);
  return (await r.json()).filter((o) => o.metadata?.mimetype);
}
async function heritages() {
  const slug = 'integration-heritages-transgenerationnels';
  const [tpl] = await lireBase('auto_soin_template', `slug=eq.${slug}&select=slug,label,audience_target,raw_text,video_storage_path,video_clips,source_doc,updated_at`);
  if (!tpl?.raw_text || !tpl.video_clips?.length) throw new Error(`auto_soin_template ${slug} illisible`);
  const extraits = tpl.video_clips.map((c) => ({ cle: c.label, genre: 'extrait de la vidéo',
    vidéo: tpl.source_doc, passage: `${mmss(c.start_sec)}–${mmss(c.end_sec)}`, verbatim: c.verbatim }));
  const fin = Math.max(...tpl.video_clips.map((c) => c.end_sec));
  return {
    titre: `${tpl.label} — ${tpl.source_doc.replace(/\s*\([^)]*\)$/, '')}`,
    description: `Le modèle d'auto-soin « ${tpl.label} » (${tpl.audience_target}) : la vidéo « ${tpl.source_doc} », mot pour mot `
      + `— ce qu'est une entité, les 3 catégories (parasites, petites entités, grosses entités), « nous en avons toutes », et les `
      + 'symptômes localisés (elles se nourrissent de la souffrance et aggravent les symptômes là où elles se posent : muscle, '
      + `vésicule, utérus, vessie). Le texte transcrit s'arrête à ${mmss(fin)} : la suite de la vidéo n'est pas dans la base.`,
    versions: [{
      stade: 3, app: `Auto-soin — modèle « ${tpl.label} »`, nom: `${tpl.video_clips.length} extraits · ${tpl.source_doc}`,
      source: `base qodnztqsawsofimbsfhb · auto_soin_template · ${slug}`, commit: `maj ${tpl.updated_at.slice(0, 10)}`,
      entrees: [
        { cle: `${tpl.label} — Comment savoir si vous avez une entité en vous`, genre: 'modèle d\'auto-soin', slug,
          public: tpl.audience_target, video: tpl.source_doc, fichier_video: tpl.video_storage_path,
          extraits: tpl.video_clips.map((c) => `${c.label} (${mmss(c.start_sec)}–${mmss(c.end_sec)})`),
          transcrit_jusqu_a: mmss(fin), texte: tpl.raw_text },
        ...extraits,
      ],
    }],
  };
}

// ── Après avoir libéré la bipolarité transgénérationnelle accumulée dans les lignées (programme Priv) ────────────────
// 12.12.2026, Patrick (fenêtre de bee srotas) : « je veux que le savoir de priv.svlbh.com/programmes/apres-liberation-
// bipolarité lignée soit ajouté à DiGiSha ». Le programme ne vit dans aucun dépôt : c'est la base (auto_soin_program, slug
// apres-liberation-bipolarite-lignees, et ses blocs auto_soin_module), lue telle quelle par l'API REST comme les
// héritages. Public apprenante-st2 → ST2. Une entrée pour le programme, une par bloc, dans l'ordre de la page ; le texte
// de chaque bloc est celui que la page affiche (description), mot pour mot.
async function apresBipolarite() {
  const slug = 'apres-liberation-bipolarite-lignees';
  const [p] = await lireBase('auto_soin_program', `slug=eq.${slug}&select=id,slug,label,description,audience,day_subtitles,updated_at`);
  if (!p?.id) throw new Error(`auto_soin_program ${slug} illisible`);
  const lignes = await lireBase('auto_soin_program_module',
    `program_id=eq.${p.id}&select=sort_order,day_index,auto_soin_module(slug,label,kind,description,content_url,is_active,updated_at)&order=sort_order`);
  const blocs = lignes.map((l) => ({ ...l.auto_soin_module, jour: l.day_index })).filter((m) => m.label && m.is_active !== false);
  if (!blocs.length || blocs.some((m) => !m.description)) throw new Error(`blocs de ${slug} illisibles`);
  const jours = Object.entries(p.day_subtitles ?? {}).filter(([k]) => /^\d+$/.test(k)).map(([k, v]) => `Jour ${k} — ${v}`);
  const maj = [p.updated_at, ...blocs.map((m) => m.updated_at)].filter(Boolean).sort().at(-1).slice(0, 10);
  const genre = { GUIDE: 'bloc guide', EXERCICE: 'exercice' };
  // 12.12.2026, Patrick : « il va falloir modifier DiGiSha pour que les médias y entrent aussi ». Les images : celles que
  // scripts/copier_images_savoir.py a copiées dans digisha-pieces (lexique/savoir-…/<dossier du bloc>/), lues là, pour que le
  // savoir ne désigne jamais une image absente. Les vidéos : leur transcription (data/transcriptions/<programme>.json).
  const conf = JSON.parse(readFileSync(join(DATA, 'images_savoirs.json'), 'utf8')).apres_liberation_bipolarite;
  const dossierDe = (m) => m.content_url?.match(new RegExp(`^bucket:programme-decouverte/${conf.source}/([^/]+)/$`))?.[1];
  const images = {};
  for (const d of conf.dossiers)
    images[d] = (await listerSeau('digisha-pieces', `lexique/${conf.cible}/${d}/`)).filter((o) => o.metadata.mimetype.startsWith('image/'));
  const transcrits = JSON.parse(readFileSync(join(DATA, 'transcriptions', `${conf.source}.json`), 'utf8'));
  const videos = transcrits.videos.map((v) => {
    const dossiers = [...new Set(v.fichiers.map((f) => f.split('/')[0]))];
    const de = blocs.filter((m) => dossiers.includes(dossierDe(m))).map((m) => m.label);
    return { ...v, de, cle: `Vidéo ${v.fichiers[0].split('/').pop().replace(/\.mp4$/, '')} (${v.duree}) — ${de.map((l) => l.split(' — ')[0]).join(' et ')}` };
  });
  const medias = (m) => {
    const d = dossierDe(m);
    if (!d) return {};
    const im = images[d] ?? [];
    const vi = videos.filter((v) => v.de.includes(m.label));
    return {
      ...(im.length ? { illustrations: im.map((o, i) => ({ chemin: `lexique/${conf.cible}/${d}/${o.name}`,
        media_type: o.metadata.mimetype, titre: `${m.label} · image ${i + 1}/${im.length}` })),
        montrer: `⟦Montrer : ${m.label}⟧` } : {}),
      ...(vi.length ? { videos: vi.map((v) => v.cle) } : {}),
    };
  };
  return {
    titre: p.label,
    description: `Le programme Priv « ${p.label} » (${p.audience}, priv.svlbh.com/programmes/${slug}), mot pour mot : `
      + `sa présentation, puis ses ${blocs.length} blocs dans l'ordre de la page, chacun avec son jour. ${p.description}`,
    versions: [{
      stade: 2, app: `Programme Priv « ${p.label} »`, nom: `${blocs.length} blocs, chacun avec son jour`,
      source: `base qodnztqsawsofimbsfhb · auto_soin_program · ${slug}`, commit: `maj ${maj}`,
      entrees: [
        { cle: p.label, genre: 'programme d\'auto-soin', slug, public: p.audience,
          page: `priv.svlbh.com/programmes/${slug}`, description: p.description, jours, blocs: blocs.map((m) => m.label) },
        ...blocs.map((m) => ({ cle: m.label, genre: genre[m.kind] ?? m.kind, jour: m.jour,
          jour_titre: p.day_subtitles?.[String(m.jour)] ?? null, texte: m.description,
          ...(m.content_url ? { media: m.content_url } : {}), ...medias(m) })),
        ...videos.map((v) => ({ cle: v.cle, genre: 'transcription de la vidéo', blocs: v.de, duree: v.duree,
          fichiers: v.fichiers.map((f) => `programme-decouverte/${conf.source}/${f}`), transcription: transcrits.modele,
          texte: v.segments.map((s) => `[${s.debut}] ${s.texte}`).join('\n') })),
      ],
    }],
  };
}

// ── Les montagnes château d'eau : le Kailash et ses pareils sur les autres continents ────────────────────────────────
// 07.12.2026, Patrick : « Le kailash est une montagne sacrée dont les 4 fleuve irriguent un 50% de l'humanité », puis
// « avec l'himalaya, Yangtsé et Mékong ce sont 50% de l'humaité que ces montagnes abreuvent » ; « oui je le veux sous forme
// de savoir », et la recherche des valeurs (« fais moi une recherche sur ces valeurs »). Ce savoir ne vit dans aucune app :
// sa source est data/sources/montagnes_chateaux_d_eau.json — ses mots tels quels, et chaque valeur avec sa source web.
function montagnes() {
  const chemin = 'data/sources/montagnes_chateaux_d_eau.json';
  const d = JSON.parse(readFileSync(join(DATA, '..', chemin), 'utf8'));
  if (!d.mots_de_patrick?.length || !d.massifs?.length) throw new Error(`${chemin} illisible`);
  const mots = d.mots_de_patrick.map((m) => `« ${m.texte} » (Patrick, ${m.quand})`);
  const asie = d.massifs.find((m) => m.continent === 'Asie');
  const page = {
    cle: 'Les montagnes château d\'eau — le Kailash et ses pareils (ce que c\'est)', genre: 'définition',
    mots_de_patrick: mots,
    texte: 'Une montagne château d\'eau est un massif d\'où partent des fleuves vers plusieurs mers : sa neige et ses glaciers '
      + 'abreuvent les peuples en aval. Le Kailash, montagne sacrée, envoie ses quatre fleuves vers les quatre directions ; avec '
      + 'l\'Himalaya, le Yangtsé et le Mékong, Patrick dit que ces montagnes abreuvent 50 % de l\'humanité. Leurs pareils : le '
      + 'Gothard et les Alpes en Europe, les Andes en Amérique latine, les Rocheuses en Amérique du Nord.',
    massifs: d.massifs.map((m) => m.cle), a_propos_des_valeurs: d.a_propos,
  };
  const chiffre = {
    cle: 'Le chiffre de 50 % — les mots de Patrick et les valeurs publiées', genre: 'mise au point',
    mots_de_patrick: mots,
    valeurs_publiees: asie.valeurs.slice(0, 4).map((v) => `${v.valeur} — ${v.mesure} (${v.source}, ${v.url})`),
    a_savoir: asie.a_savoir, lu_le: d.maj,
  };
  const massifs = d.massifs.map((m) => ({
    cle: m.cle, genre: 'massif château d\'eau', continent: m.continent, fleuves: m.fleuves, sacre: m.sacre,
    valeurs: m.valeurs.map((v) => `${v.valeur} — ${v.mesure} (${v.source}${v.url ? ', ' + v.url : ''})`),
    a_savoir: m.a_savoir, lu_le: d.maj,
  }));
  return {
    titre: 'Les montagnes château d\'eau — le Kailash, l\'Himalaya, le Gothard, les Andes, les Rocheuses',
    description: 'Le Kailash, montagne sacrée dont les quatre fleuves (Indus, Sutlej, Brahmapoutre, Karnali) partent vers les '
      + 'quatre directions, et, avec l\'Himalaya, le Yangtsé et le Mékong, les montagnes qui abreuvent 50 % de l\'humanité '
      + '(mots de Patrick, 07.12.2026) ; leurs pareils sur les autres continents : le Gothard et les Alpes (château d\'eau de '
      + 'l\'Europe), les Andes, les Rocheuses. Chaque valeur publiée porte sa source et ce qu\'elle mesure (recherche du 07.12).',
    versions: [{
      stade: 3, app: 'Savoir de Patrick (aucune app)', nom: `${d.massifs.length} massifs · ${d.massifs.reduce((n, m) => n + m.valeurs.length, 0)} valeurs sourcées`,
      source: `vlbh-energy-mcp · ${chemin}`, commit: `maj ${d.maj}`,
      entrees: [page, chiffre, ...massifs],
    }],
  };
}

// ── priv.svlbh.com/cle-electro : Phase I et Phase II (Scores de Lumière du Corps Astral), bloc par bloc ──────────────
// Une phase de la page, section par section (h2/h3/h4 → une entrée). `menus[id]` : le nom du menu (texte), ou
// { nom, choix } pour un petit menu dont les choix sont rendus avec la section, ou { nom, renvoi } vers un autre savoir.
function sectionsCleElectro(blocs, n, titre, court, menus) {
  const out = [];
  let partie, cur;
  for (const b of blocs.filter((x) => x.phase === n)) {
    if (b.type === 'h2' || b.type === 'h3' || b.type === 'h4') {
      if (b.type === 'h3') partie = b.text;
      // la page met 2.2, 2.3 et le workflow APRÈS le §3 : un sous-titre n'est rattaché à son § que si les numéros concordent
      const num = b.type === 'h4' && partie && (b.text.match(/^(\d+)\./) || [])[1];
      const dans = num && partie.startsWith(`§${num} `) ? partie : undefined;
      cur = { cle: b.type === 'h2' ? titre : `${court} · ${dans ? `${dans.replace(/^§\d+ — /, '')} · ` : ''}${b.text}`,
        genre: 'section de la page', phase: titre, ...(dans ? { partie: dans } : {}),
        ...(b.type === 'h2' && !titre.includes(b.text) ? { titre_de_la_page: b.text } : {}), contenu: [] };
      out.push(cur);
      continue;
    }
    if (!cur) throw new Error(`Clé électro ${court} : bloc avant tout titre`);
    if (b.type === 'p') cur.contenu.push(b.text);
    else if (b.type === 'ul') cur.contenu.push(...b.items.map((t) => `• ${t}`));
    else if (b.type === 'ol') cur.contenu.push(...b.items.map((t, i) => `${i + 1}. ${t}`));
    else if (b.type === 'select') {
      const m = menus[b.id];
      if (!m) throw new Error(`Clé électro : menu inconnu ${b.id}`);
      if (typeof m === 'string') cur.contenu.push(`[menu « ${m} »]`);
      else if (m.choix) cur.contenu.push(`[menu « ${m.nom} » : ${m.choix.join(' · ')}]`);
      else cur.contenu.push(`[menu « ${m.nom} » — ${m.renvoi}]`);
    } else if (b.type === 'widget') cur.contenu.push(`[instrument « ${b.id} » — dans l'app, pas rendu sur la page web]`);
    else if (b.type === 'image') cur.contenu.push(`[image : ${b.text}]`);
    else throw new Error(`Clé électro : bloc ${b.type} non lu`);
  }
  return out.filter((e) => e.contenu.length);
}

function cleElectroPhases() {
  const blocs = JSON.parse(lire('cleElectro'));
  const PHASES = {
    1: 'Phase I — Libération hermétiques des PN (Programmes négatifs) de défunts',
    2: 'Phase II — Identification du Faulty Core Belief System',
  };
  const MENUS = {
    'programme-negatif': 'Programmes Négatifs', 'fcd-select': 'FCD',
    'session-phase2-select': 'Session Phase 2 — Étapes', 'session-reference-phase2': 'Session Phase 2 — Référence',
  };
  const sections = (n) => sectionsCleElectro(blocs, n, PHASES[n], n === '1' ? 'Phase I' : 'Phase II', MENUS);
  const p1 = sections('1');
  const p2 = sections('2');
  if (!p1.length || p2.length < 8 || !p2.some((e) => /SLCorA/.test(e.cle))) throw new Error('Clé électro illisible');
  p1.find((e) => e.cle.includes('Principe fondateur')).renvoi =
    'les 120 programmes négatifs et les 7 FCD de ces deux menus : savoir « programmes_negatifs »';
  const etapes = JSON.parse(lire('cleElectroS2'));
  const parSession = [...new Set(etapes.map((x) => x.category))].map((c) => ({
    cle: c, genre: 'session de référence (menu « Session Phase 2 — Étapes »)', phase: PHASES[2],
    etapes: etapes.filter((x) => x.category === c).map((x) => x.label),
  }));
  const reference = JSON.parse(lire('cleElectroRef'));
  return {
    titre: 'Clé électro — Phase I et Phase II · Scores de Lumière du Corps Astral (SLCorA)',
    description: 'Le texte des Phases I et II de priv.svlbh.com/cle-electro, section par section. Phase II : SLCorA (Score '
      + 'de Lumière du Corps Astral), SLSA_T→P (baseline 1455 AD), SLCorA_combiné et ses opérateurs d\'influence, Ratio de '
      + 'Traumatisme Cosmique et ses seuils, exemple validé de Mars, workflow de l\'Écran du Jour ; les sessions de référence '
      + 'de ses menus. Cherche « SLCorA », « Ratio », « Mars », « opérateur ».',
    versions: [
      version('cleElectro', `Phases I et II — ${p1.length + p2.length} sections`, [
        { cle: 'Scores de Lumière du Corps Astral — Clé électro Phase II (comment lire)', genre: 'usage',
          texte: 'Dans la Clé électro (priv.svlbh.com/cle-electro, onglets par phase), la Phase II « Identification du '
            + 'Faulty Core Belief System » porte les Scores de Lumière du Corps Astral : le SLCorA (2.1), sa formule '
            + 'combinée et ses opérateurs (2.2, 2.3), le Ratio de Traumatisme Cosmique (§3) et le workflow de l\'Écran du '
            + 'Jour. La Phase I « Libération hermétiques des PN » tient en deux menus, Programmes Négatifs et FCD, '
            + 'dont le contenu est le savoir « programmes_negatifs ». Les sections sont rendues dans l\'ordre de la page.',
          sections: [...p1, ...p2].map((e) => e.cle) },
        ...p1, ...p2,
      ]),
      version('cleElectroS2', `Session Phase 2 — Étapes (${parSession.length} sessions, ${etapes.length} lignes)`, parSession),
      version('cleElectroRef', `Session Phase 2 — Référence (${reference.length} sessions)`, [
        { cle: 'Session Phase 2 — Référence', genre: 'menu de la Phase II', phase: PHASES[2],
          sessions: reference.map((x) => x.label) },
      ]),
    ],
  };
}

// 08.12.2026, Patrick : « je veux ajouter le savoir de la Phase IV LIbération es Musculus Deltoidus transgénérationnels
// hérités à DiGiSha ». Même page (guide_pages.json, phase « 4 ») ; ses petits menus sont rendus avec leurs choix, celui des
// 67 énergies parasitaires renvoie au savoir « energies_parasitaires » (même liste, 19 temporaires et 48 permanentes).
function cleElectroPhase4() {
  const blocs = JSON.parse(lire('cleElectro'));
  const jeu = (nom) => JSON.parse(readFileSync(join(dirname(chemin('cleElectro')), 'datasets', `${nom}.json`), 'utf8'));
  const choix = (nom) => jeu(nom).map((x) => x.label);
  const parasites = jeu('energies_parasitaires_select');
  if (parasites.length !== 67) throw new Error(`Clé électro Phase IV : ${parasites.length} énergies parasitaires, 67 attendues`);
  const ONGLET = 'Phase IV — Libération des Musculus Deltoidus transgénérationnels hérités';
  const MENUS = {
    'lignee-select': { nom: 'Lignée', choix: choix('lignee_select') },
    'generations-select': { nom: 'Générations', choix: choix('generations_select') },
    'etat-emotionnel-select': { nom: 'État Émotionnel', choix: choix('etat_emotionnel_select') },
    'cercle-achat-select': { nom: 'Cercle d\'Achat', choix: choix('cercle_achat_select') },
    'energies-parasitaires-select': { nom: '⚡ Énergies Parasitaires',
      renvoi: 'les 67 énergies parasitaires (19 temporaires, 48 permanentes) : savoir « energies_parasitaires »' },
  };
  const s4 = sectionsCleElectro(blocs, '4', ONGLET, 'Phase IV', MENUS);
  const titrePage = blocs.find((x) => x.phase === '4' && x.type === 'h2')?.text;
  if (s4.length < 2 || !titrePage) throw new Error('Clé électro Phase IV illisible');
  return {
    titre: 'Clé électro — Phase IV · Libération des Musculus Deltoidus transgénérationnels hérités',
    description: `Le texte de la Phase IV de priv.svlbh.com/cle-electro (titre de la page : « ${titrePage} »), section par `
      + 'section, avec les choix de ses menus (Lignée, Générations, État Émotionnel, Cercle d\'Achat) : énergies temporaires '
      + 'et permanentes, croyances transmises par les ancêtres, check-up du processus de libération. Cherche « Phase IV », '
      + '« Deltoidus », « CBS transgénérationnel », « lignée », « générations ».',
    versions: [version('cleElectro', `Phase IV — ${s4.length} sections`, [
      { cle: 'Musculus Deltoidus transgénérationnels hérités — Clé électro Phase IV (comment lire)', genre: 'usage',
        texte: `Dans la Clé électro (priv.svlbh.com/cle-electro, onglets par phase), l'onglet « Phase IV » s'intitule `
          + `« Libération des Musculus Deltoidus transgénérationnels hérités » ; sa page porte le titre « ${titrePage} ». `
          + 'Les sections sont rendues dans l\'ordre de la page ; un menu est rendu avec ses choix, ou renvoie au savoir '
          + 'qui le contient.',
        sections: s4.map((e) => e.cle) },
      ...s4,
    ])],
  };
}

// ── cockpit.svlbh.com/benshen : Benshen · Chrono-Acupuncture (GB13 本神, Quatre Piliers Bazi, Linggui Bafa) ─────────────
// La page calcule en direct, pour une date, une heure et un lieu : le vrai temps solaire local, les Quatre Piliers, puis les
// deux points Linggui Bafa du créneau. Le savoir porte ses textes, ses tables et ses règles de calcul — les nombres sont LUS
// dans son code, jamais recopiés — et la table entière des points Linggui Bafa (10 troncs du jour × 12 créneaux), rendue par
// SON module et recoupée ici avec la règle décrite. Un exemple, à un instant fixe, montre la chaîne de bout en bout.
const MOIS_FR = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
async function benshen() {
  const page = lire('benshenPage');
  const codeBazi = lire('benshenBazi');
  const codeBafa = lire('benshenBafa');
  const un = (texte, re, quoi) => { const m = texte.match(re); if (!m) throw new Error(`benshen : ${quoi} introuvable`); return m[1]; };
  // JSX → texte : les balises et les {" "} disparaissent, les entités sont rendues
  const jsx = (h) => h.replace(/\{" "\}/g, ' ').replace(/<[^>]+>/g, '').replace(/&apos;/g, "'").replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ').trim();
  const B = await module_('benshenBazi');
  const { BENSHEN } = await module_('benshenPoint');
  const L = await module_('benshenBafa');
  const tronc = (t) => `${t.fr} ${t.zh}`;
  const branche = (z) => `${z.fr} ${z.zh}`;
  const yy = (x) => (x.yin ? 'Yin' : 'Yang');

  // ── l'écran ──
  const titre = jsx(un(page, /<h1[^>]*>([\s\S]*?)<\/h1>/, 'le titre'));
  const chapeau = jsx(un(page, /<\/h1>\s*<p[^>]*>([\s\S]*?)<\/p>/, 'le chapeau'));
  const plan = [...page.matchAll(/^\/\/ (\d\)) (.+)$/gm)].map((m) => `${m[1]} ${m[2]}`);
  const sections = [...page.matchAll(/<h2[^>]*>([\s\S]*?)<\/h2>/g)].map((m) => jsx(m[1]));
  const etiquettes = [...page.matchAll(/<BafaCard label="([^"]+)"/g)].map((m) => m[1]);
  const groupes = [...page.matchAll(/<optgroup label="([^"]+)"/g)].map((m) => m[1]);
  const lexique = [...un(page, /const BAFA_TRANSLATION: Record<string, string> = \{([\s\S]*?)\};/, 'le lexique Bafa')
    .matchAll(/(\w+): "([^"]+)"/g)].map((m) => [m[1], m[2]]);
  const traduction = Object.fromEntries(lexique);
  const noteBornes = jsx(un(page, /(Bornes des termes solaires[\s\S]*?)<\/p>/, 'la note des bornes'));
  const mention = jsx(un(page, /(Contenu MTC standard[^{<]*)/, 'la mention de la carte GB13'));
  const parDefaut = un(page, /useState<string>\("(\w+)"\)/, 'le méridien ouvert au départ');
  if (plan.length !== 5 || sections.length !== 5 || etiquettes.length !== 2 || groupes.length !== 2 || lexique.length !== 8)
    throw new Error(`benshen : la page a changé (${plan.length} lignes de plan, ${sections.length} sections, ${etiquettes.length} `
      + `étiquettes Bafa, ${groupes.length} groupes du sélecteur, ${lexique.length} mots du lexique)`);
  for (const t of ['Heure configurée :', '→ UTC :', '+ correction longitude (lon', '= vrai temps solaire à', 'les 4 piliers Bazi',
    'Créneau {bafa.hourLabel} · {bafa.diZhiName} · jour Tian Gan {bafa.tianGanName}', '(selon troncs du jour)',
    'Ouverture : variable — Linggui Bafa', 'Point de confluence', 'Couplé avec', 'Points clés'])
    if (!page.includes(t)) throw new Error(`benshen : la page ne dit plus « ${t} »`);

  // ── le vrai temps solaire local ──
  if (!codeBazi.includes('const solarOffset = (longitude / 15) * 3600;'))
    throw new Error('benshen : la correction du vrai temps solaire n\'est plus longitude / 15 × 3600');
  const tlt = {
    cle: 'Vrai temps solaire local (True Local Time)', genre: 'instrument de la page',
    ce_que_c_est: 'l\'heure UTC décalée de la longitude du lieu : correction = longitude ÷ 15 heures (longitude × 240 secondes), '
      + 'positive à l\'est de Greenwich, négative à l\'ouest ; le fuseau horaire et l\'heure d\'été n\'y entrent pas',
    a_quoi_il_sert: 'c\'est à cette heure-là que la page lit l\'année, le mois, le jour et l\'heure des Quatre Piliers, et le créneau '
      + 'Linggui Bafa',
    entree: `une date et une heure (au départ : l'instant présent) et un lieu (au départ : ${B.DEFAULT_PLACE.label})`,
    calcul_affiche: ['Heure configurée : <heure> (<fuseau>, UTC±n)', '→ UTC : <heure>',
      '+ correction longitude (lon <longitude>°/15) = <correction>', '= vrai temps solaire à <lieu> (utilisé pour les 4 piliers Bazi).'],
    lieux: B.PLACES.map((p) => `${p.label} · ${p.timeZone} · lon ${p.longitude.toFixed(2)}° → `
      + B.formatCorrection(B.trueLocalTimeCorrectionSeconds(p.longitude, 0))),
  };

  // ── les Quatre Piliers : les règles, avec les nombres lus dans le code ──
  const termesCode = [...codeBazi.matchAll(/\{ month: (\d+), day: (\d+), branch: (\d+) \}, \/\/ (\S+) (\S+) → (\S+) (\S+)/g)]
    .map((m) => ({ mois: +m[1], jour: +m[2], branche: +m[3], zh: m[4] }));
  const termesDits = [...codeBazi.matchAll(/^\/\/   (\S+) (\S+) ≈ (\d+) (\S+)\s+→ (.+)$/gm)]
    .map((m) => ({ pinyin: m[1], zh: m[2], jour: +m[3], texte: `${m[1]} ${m[2]} ≈ ${m[3]} ${m[4]} → ${m[5].trim()}` }));
  if (termesCode.length !== 12 || termesDits.length !== 12 || termesCode.some((t, i) => t.zh !== termesDits[i].zh || t.jour !== termesDits[i].jour))
    throw new Error('benshen : les 12 termes solaires du commentaire ne sont plus ceux du code');
  const debut = un(codeBazi, /parts\.month < (\d+ \|\| \(parts\.month === \d+ && parts\.day < \d+)\)/, 'le début de l\'année solaire').match(/\d+/g).map(Number);
  if (debut[0] !== termesCode[0].mois || debut[1] !== termesCode[0].mois || debut[2] !== termesCode[0].jour)
    throw new Error('benshen : l\'année solaire ne commence plus au premier terme solaire de la table');
  const refAnnee = un(codeBazi, /Référence canonique : (\d{4}) = 甲子/, 'l\'année de référence');
  const decal = un(codeBazi, /\(\(solarYear - (\d+)\) % 10/, 'le décalage du cycle des années');
  if (un(codeBazi, /\(\(solarYear - (\d+)\) % 12/, 'le décalage des branches de l\'année') !== decal)
    throw new Error('benshen : tronc et branche de l\'année ne partent plus de la même référence');
  const regleDuCode = (nom) => Object.fromEntries([...un(codeBazi, new RegExp(`const ${nom}: Record<number, number> = \\{([\\s\\S]*?)\\};`), nom)
    .matchAll(/(\d+): (\d+),/g)].map((m) => [+m[1], +m[2]]));
  const tigres = regleDuCode('yinStemByYearStem');
  const rats = regleDuCode('ziStemByDayStem');
  if (Object.keys(tigres).length !== 10 || Object.keys(rats).length !== 10)
    throw new Error('benshen : la règle des 5 tigres ou des 5 rats ne couvre plus les 10 troncs');
  const regle = (c, de, vers) => {
    const sources = (cible) => Object.keys(c).map(Number).filter((k) => c[k] === cible).sort((a, b) => a - b);
    return [...new Set(Object.values(c))].sort((a, b) => sources(a)[0] - sources(b)[0])
      .map((cible) => `${de} ${sources(cible).map((k) => tronc(B.TIAN_GAN[k])).join(' ou ')} → ${vers} ${tronc(B.TIAN_GAN[cible])}`);
  };
  const dateRef = (code, re, quoi) => {
    const [a, m, j] = un(code, re, quoi).split(', ').map(Number);
    return `${j === 1 ? '1er' : j} ${MOIS_FR[m]} ${a}`;
  };
  const refTronc = dateRef(codeBazi, /function dayGanIndex[\s\S]*?Date\.UTC\((\d+, \d+, \d+)\)/, 'la référence du tronc du jour');
  const refBranche = dateRef(codeBazi, /function dayZhiIndex[\s\S]*?const ref = Date\.UTC\((\d+, \d+, \d+)\)/, 'la référence de la branche du jour');
  if (!codeBazi.includes('Math.floor(((hour + 1) % 24) / 2)'))
    throw new Error('benshen : la double-heure n\'est plus calculée de la même façon');

  // ── Linggui Bafa : les tables lues dans le code, la table entière rendue par le module ──
  const tab = (nom) => JSON.parse(un(codeBafa, new RegExp(`const ${nom} = (\\[[^\\]]*\\]);`), nom));
  const coefTronc = tab('TIAN_GAN_COEFF');
  const coefBranche = tab('DI_ZHI_COEFF');
  const paires = [...un(codeBafa, /const BAFA_PAIR_MAP[^=]*= \[([\s\S]*?)\n\];/, 'BAFA_PAIR_MAP').matchAll(/\{ upper: (\d+), lower: (\d+) \}/g)]
    .map((m) => [+m[1], +m[2]]);
  if (coefTronc.length !== 10 || coefBranche.length !== 12 || paires.length !== 9 || L.BAFA_POINTS.length !== 8)
    throw new Error('benshen : les tables Linggui Bafa ont changé de taille');
  if (L.BAFA_POINTS.some((p) => !traduction[p.pinyin]))
    throw new Error('benshen : un point Bafa n\'a pas sa traduction dans le lexique de la page');
  if (dateRef(codeBafa, /function tianGanIndex[\s\S]*?Date\.UTC\((\d+, \d+, \d+)\)/, 'la référence Linggui Bafa') !== refTronc)
    throw new Error('benshen : Linggui Bafa et les Quatre Piliers ne comptent plus le tronc du jour depuis la même date');
  const court = (p) => `${p.code} ${p.pinyin} (${p.vessel})`;
  const parTronc = new Map();
  for (let i = 0; i < 10; i++) {              // dix jours de suite portent les dix troncs ; midi, heure locale, comme le module relit la date
    const creneaux = L.bafaSlotsForDay(new Date(2026, 0, 1 + i, 12));
    parTronc.set(creneaux[0].tianGanIndex, creneaux);
  }
  if (parTronc.size !== 10) throw new Error('benshen : dix jours de suite ne rendent plus les dix troncs');
  const jours = B.TIAN_GAN.map((t, i) => {
    const creneaux = parTronc.get(i);
    if (creneaux.length !== 12) throw new Error(`benshen : ${creneaux.length} créneaux au lieu de 12 (jour ${t.fr})`);
    for (const r of creneaux) {               // la règle décrite doit rendre ce que le module calcule
      const [haut, bas] = paires[(coefTronc[i] + coefBranche[r.diZhiIndex] - 1) % 9];
      if (r.upper.id !== haut || r.lower.id !== bas || r.tianGanName !== t.fr)
        throw new Error(`benshen : la règle Linggui Bafa décrite ne rend plus le calcul du module (jour ${t.fr}, ${r.hourLabel})`);
    }
    return {
      cle: `Linggui Bafa — jour ${tronc(t)}`, genre: 'points Linggui Bafa ouverts, créneau par créneau',
      tronc_du_jour: `${tronc(t)} ${t.pinyin} · ${t.element} · ${yy(t)} · tronc ${i + 1} sur 10`,
      creneaux: creneaux.map((r) => `${r.hourLabel} · ${r.diZhiName} : ${etiquettes[0].toLowerCase()} ${court(r.upper)} ; `
        + `${etiquettes[1].toLowerCase()} ${court(r.lower)}`),
    };
  });
  const pointsBafa = {
    cle: 'Linggui Bafa 灵龟八法 — les 8 points de confluence et leur vaisseau', genre: 'table',
    points: L.BAFA_POINTS.map((p) => `${p.id} · ${p.code} · ${p.pinyin} (${traduction[p.pinyin]}) · ${p.vessel}`),
  };
  const regleBafa = {
    cle: 'Linggui Bafa — comment la page choisit les deux points d\'un créneau', genre: 'instrument de la page',
    entree: `le tronc du JOUR (le ${refTronc} est un jour ${tronc(B.TIAN_GAN[0])}, puis un tronc par jour) et la branche de la `
      + 'double-heure, lus tous deux au vrai temps solaire local',
    coefficient_du_tronc_du_jour: B.TIAN_GAN.map((t, i) => `${tronc(t)} : ${coefTronc[i]}`),
    coefficient_de_la_branche_de_l_heure: B.DI_ZHI.map((z, i) => `${branche(z)} ${z.hourLabel} : ${coefBranche[i]}`),
    calcul: 'somme = coefficient du tronc du jour + coefficient de la branche de l\'heure ; rang = (somme − 1) modulo 9 ; '
      + 'le rang donne la paire de points',
    paire_par_rang: paires.map(([haut, bas], i) => `rang ${i} : ${court(L.BAFA_POINTS[haut - 1])} + ${court(L.BAFA_POINTS[bas - 1])}`),
    affichage: `« Créneau <double-heure> · <branche> · jour Tian Gan <tronc> », puis « ${etiquettes[0]} » et « ${etiquettes[1]} » : `
      + 'code, pinyin et sa traduction, vaisseau',
    table_entiere: `une entrée par tronc du jour, de « Linggui Bafa — jour ${tronc(B.TIAN_GAN[0])} » à « Linggui Bafa — jour `
      + `${tronc(B.TIAN_GAN[9])} »`,
  };

  // ── un exemple, à un instant fixe : la chaîne entière, rendue par les modules de la page ──
  const EXEMPLE = new Date(Date.UTC(2026, 11, 9, 11, 0, 0));    // le 9 décembre 2026 à 12h00, heure de Zurich
  const lieu = B.DEFAULT_PLACE;
  const hms = (d, tz) => d.toLocaleTimeString('fr-CH', { timeZone: tz, hour: '2-digit', minute: '2-digit', second: '2-digit' });
  const offset = B.utcOffsetSeconds(lieu.timeZone, EXEMPLE);
  const fp = B.fourPillars(EXEMPLE, lieu.longitude, lieu.timeZone);
  // le même appel que la page ; la date est donnée en heure locale parce que le module la relit en heure locale
  const bafaEx = L.bafaForDate(new Date(fp.parts.year, fp.parts.month - 1, fp.parts.day, 12), fp.parts.hour);
  if (bafaEx.tianGanIndex !== fp.day.gan.index)
    throw new Error('benshen : dans l\'exemple, Linggui Bafa et le pilier du jour ne portent pas le même tronc');
  const point = (p) => `${p.code} ${p.pinyin} · ${traduction[p.pinyin]} · ${p.vessel}`;
  const exemple = {
    instant: `${EXEMPLE.toLocaleDateString('fr-CH', { timeZone: lieu.timeZone, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}, `
      + `${hms(EXEMPLE, lieu.timeZone)}, ${lieu.label}`,
    vrai_temps_solaire: [
      `Heure configurée : ${hms(EXEMPLE, lieu.timeZone)} (${lieu.timeZone}, UTC${offset >= 0 ? '+' : ''}${(offset / 3600).toFixed(0)})`,
      `→ UTC : ${hms(EXEMPLE, 'UTC')}`,
      `+ correction longitude (lon ${lieu.longitude.toFixed(2)}°/15) = ${B.formatCorrection(B.trueLocalTimeCorrectionSeconds(lieu.longitude, offset))}`,
      `= vrai temps solaire à ${lieu.label.split(' · ')[0]} : ${hms(B.toTrueLocalTime(EXEMPLE, lieu.longitude, lieu.timeZone), 'UTC')}`,
    ],
    piliers: [fp.hour, fp.day, fp.month, fp.year]
      .map((p) => `${p.label} ${B.ganZhiZh(p)} ${B.ganZhiPinyin(p)} · ${p.zhi.animalEn} · ${p.gan.element} · ${p.zhi.element}`),
    linggui_bafa: [`Créneau ${bafaEx.hourLabel} · ${bafaEx.diZhiName} · jour Tian Gan ${bafaEx.tianGanName}`,
      `${etiquettes[0]} : ${point(bafaEx.upper)}`, `${etiquettes[1]} : ${point(bafaEx.lower)}`],
    najia: `Najia 纳甲 : (selon troncs du jour) — ${B.najiaHint(fp)}`,
  };
  const piliers = {
    cle: 'Les Quatre Piliers — Bazi 四柱 (comment la page les calcule)', genre: 'instrument de la page',
    un_pilier: 'un tronc céleste (Tian Gan 天干) + une branche terrestre (Di Zhi 地支)',
    affichage: 'quatre cartes dans l\'ordre Heure · Jour · Mois · Année ; chacune montre le binôme en chinois et en pinyin, l\'animal de '
      + 'la branche en anglais, puis l\'élément du tronc et celui de la branche',
    lu_au: 'vrai temps solaire local du lieu choisi (année, mois, jour, heure)',
    annee: `l'année solaire commence à ${termesDits[0].pinyin} ${termesDits[0].zh} (≈ ${termesCode[0].jour} ${MOIS_FR[termesCode[0].mois - 1]}) : `
      + `avant cette date, c'est encore l'année précédente. Référence ${refAnnee} = 甲子 (${tronc(B.TIAN_GAN[0])}, ${branche(B.DI_ZHI[0])}) : `
      + `tronc = (année − ${decal}) modulo 10, branche = (année − ${decal}) modulo 12, comptés dans l'ordre des deux tables`,
    mois: {
      branche: 'celle du dernier « 节 » franchi (le terme solaire qui ouvre chaque mois solaire), aux dates fixes ci-dessous',
      termes_solaires: termesDits.map((t) => t.texte),
      tronc: `règle des « 5 tigres » 五虎遁 : le tronc du mois ${branche(B.DI_ZHI[2])} (premier mois solaire) dépend du tronc de l'année, `
        + 'puis un tronc de plus par mois solaire',
      cinq_tigres: regle(tigres, 'année', `mois ${branche(B.DI_ZHI[2])} :`),
    },
    jour: `tronc : le ${refTronc} est un jour ${tronc(B.TIAN_GAN[0])}, puis un tronc par jour (modulo 10) ; branche : le ${refBranche} est `
      + `un jour 甲子 (branche ${branche(B.DI_ZHI[0])}), puis une branche par jour (modulo 12)`,
    heure: {
      branche: `la double-heure, de ${branche(B.DI_ZHI[0])} (${B.DI_ZHI[0].hourLabel}) à ${branche(B.DI_ZHI[11])} (${B.DI_ZHI[11].hourLabel}) : `
        + 'voir « Les 12 Branches terrestres »',
      tronc: `règle des « 5 rats » 五鼠遁 : le tronc de l'heure ${branche(B.DI_ZHI[0])} (${B.DI_ZHI[0].hourLabel}) dépend du tronc du jour, `
        + 'puis un tronc de plus par double-heure',
      cinq_rats: regle(rats, 'jour', `heure ${branche(B.DI_ZHI[0])} :`),
    },
    precision: noteBornes,
    exemple_rendu_par_le_module: exemple,
  };

  // ── les tables : troncs, branches, méridiens, vaisseaux ──
  const paire = (a, b, quoi) => { if (!b) throw new Error(`benshen : ${quoi} sans correspondance (${a})`); return b; };
  const troncs = {
    cle: 'Les 10 Troncs célestes 天干 (Tian Gan)', genre: 'table',
    troncs: B.TIAN_GAN.map((t) => `${t.index + 1} · ${tronc(t)} ${t.pinyin} · ${t.element} · ${yy(t)}`),
  };
  const branches = {
    cle: 'Les 12 Branches terrestres 地支 (Di Zhi) et leurs doubles-heures', genre: 'table',
    branches: B.DI_ZHI.map((z) => {
      const m = paire(z.hourLabel, B.ORGAN_MERIDIANS.find((x) => x.hourLabel === z.hourLabel), 'double-heure');
      // la page affiche l'animal en anglais : on le donne à côté du français quand il s'écrit autrement
      const animal = z.animalEn === z.animalFr ? z.animalFr : `${z.animalFr} (${z.animalEn})`;
      return `${z.index + 1} · ${branche(z)} ${z.pinyin} · ${animal} · ${z.element} · ${yy(z)} · ${z.hourLabel} · `
        + `méridien ouvert : ${m.code} ${m.name}`;
    }),
  };
  // une fiche par tronc et par branche : ce que la page et son code en disent, rassemblé (rien n'est ajouté)
  const fichesTroncs = B.TIAN_GAN.map((t, i) => ({
    cle: `Tronc céleste ${tronc(t)} (${t.pinyin})`, genre: 'tronc céleste (Tian Gan)', rang: `${i + 1} sur 10`, element: t.element, polarite: yy(t),
    comme_tronc_de_l_annee: `le mois ${branche(B.DI_ZHI[2])} porte alors le tronc ${tronc(B.TIAN_GAN[tigres[i]])} (règle des 5 tigres)`,
    comme_tronc_du_jour: `l'heure ${branche(B.DI_ZHI[0])} (${B.DI_ZHI[0].hourLabel}) porte alors le tronc ${tronc(B.TIAN_GAN[rats[i]])} (règle des 5 rats)`,
    coefficient_linggui_bafa: coefTronc[i], points_linggui_bafa: `voir « Linggui Bafa — jour ${tronc(t)} »`,
  }));
  const fichesBranches = B.DI_ZHI.map((z, i) => {
    const m = paire(z.hourLabel, B.ORGAN_MERIDIANS.find((x) => x.hourLabel === z.hourLabel), 'double-heure');
    const terme = paire(z.fr, termesDits[termesCode.findIndex((t) => t.branche === i)], 'branche sans terme solaire');
    return {
      cle: `Branche terrestre ${branche(z)} — ${z.animalFr} (${z.hourLabel})`, genre: 'branche terrestre (Di Zhi)', rang: `${i + 1} sur 12`,
      pinyin: z.pinyin, animal: z.animalEn === z.animalFr ? z.animalFr : `${z.animalFr} (${z.animalEn})`, element: z.element, polarite: yy(z),
      double_heure: z.hourLabel, meridien_ouvert: `${m.code} — ${m.name} ${m.zh}`, mois_solaire: terme.texte,
      coefficient_linggui_bafa: coefBranche[i],
    };
  });
  const meridiensOrganes = B.ORGAN_MERIDIANS.map((m) => {
    const z = paire(m.hourLabel, B.DI_ZHI.find((x) => x.hourLabel === m.hourLabel), 'méridien');
    return {
      cle: `${m.code} — ${m.name} ${m.zh} (${m.hourLabel})`, genre: 'méridien d\'organe (Zi Wu Liu Zhu)', pinyin: m.pinyin, element: m.element,
      ouverture: m.hourLabel, double_heure: `${branche(z)} · ${z.animalFr}`, points_cles: m.keyPoints.map((k) => `${k.code} — ${k.role}`),
    };
  });
  const vaisseaux = B.EXTRA_VESSELS.map((v) => {
    const p = paire(v.code, L.BAFA_POINTS.find((x) => x.vessel === v.code), 'vaisseau');
    return {
      cle: `${v.code} ${v.zh} — vaisseau extraordinaire`, genre: 'vaisseau extraordinaire (Linggui Bafa)', pinyin: v.pinyin,
      ouverture: 'variable — Linggui Bafa', point_de_confluence: v.confluencePoint, couple_avec: v.pairedWith,
      dans_la_table_linggui_bafa: `${p.code} ${p.pinyin} · ${traduction[p.pinyin]}`,
    };
  });
  const noteNajia = un(codeBazi, /\/\/ ── Najia[^\n]*\n((?:\/\/ .*\n)+)export function najiaHint/, 'la note Najia')
    .split('\n').map((l) => l.replace(/^\/\/ ?/, '')).join(' ').replace(/\s+/g, ' ').trim();
  // Un « statut » fait paraître l'entrée dans cockpit /admin/digisha/savoirs, sous « écrit mais pas encore validé par toi ».
  // Il est tiré de la source : le jour où la page ne dit plus « faute de source validée » / « à valider », il disparaît.
  const najia = {
    cle: 'Najia 纳甲 — esquisse', genre: 'instrument de la page (esquisse)',
    affichage: 'Najia 纳甲 : (selon troncs du jour) — tronc du jour <chinois> <pinyin> (<élément>)',
    note_du_code: noteNajia,
    ...(/faute de source validée/.test(noteNajia)
      ? { statut: 'Najia : esquisse seulement — la méthode exacte attend une source validée par Patrick (écrit dans le code de la page)' } : {}),
  };

  const laPage = {
    cle: 'cockpit.svlbh.com/benshen — la page Benshen · Chrono-Acupuncture', genre: 'page du cockpit (réservée à Patrick)',
    titre, chapeau, plan_de_l_ecran: plan, sections,
    ce_qu_elle_calcule: 'en direct, pour une date, une heure et un lieu : le vrai temps solaire local, les Quatre Piliers Bazi, puis les '
      + 'deux points Linggui Bafa du créneau ; elle montre ensuite la carte du point GB13 Benshen et, par un sélecteur, l\'heure '
      + 'd\'ouverture et les points clés d\'un méridien',
    selecteur_de_meridien: {
      groupes, ouvert_au_depart: parDefaut,
      fiche_d_un_meridien: 'nom chinois et français, code, pinyin, élément, « Ouverture : <double-heure> », « Points clés »',
      fiche_d_un_vaisseau: '« Ouverture : variable — Linggui Bafa », « Point de confluence », « Couplé avec »',
    },
    nature: 'un instrument : il calcule à la demande. Ce savoir en donne les tables, les règles, la table entière des points Linggui Bafa '
      + 'par tronc du jour et un exemple ; les piliers d\'un instant précis se lisent sur la page',
  };
  const lexiqueBafa = { cle: 'Lexique pinyin Bafa', genre: 'lexique de la page', traductions: lexique.map(([k, v]) => `${k} · ${v}`) };
  const carte13 = {
    cle: `${BENSHEN.code} Benshen ${BENSHEN.zh} — ${BENSHEN.translation}`, genre: 'point d\'acupuncture (carte de la page)',
    code: BENSHEN.code, zh: BENSHEN.zh, pinyin: BENSHEN.pinyin, traduction: BENSHEN.translation, meridien: BENSHEN.meridian,
    localisation: BENSHEN.location, fonctions: [...BENSHEN.functions], mention_de_la_page: mention, note_svlbh: BENSHEN.svlbhNote,
    ...(/à valider/i.test(BENSHEN.svlbhNote)
      ? { statut: 'GB13 Benshen : la note SVLBH de la carte est marquée « à valider » dans le code de la page — pas encore validée par Patrick' } : {}),
  };
  return {
    titre: 'Benshen · Chrono-Acupuncture — GB13 本神, Quatre Piliers Bazi, Linggui Bafa (cockpit)',
    description: 'La page cockpit.svlbh.com/benshen : le point GB13 Benshen 本神 « Racine de l\'Esprit » (localisation, fonctions), le '
      + 'vrai temps solaire local d\'un lieu, les Quatre Piliers Bazi 四柱 (10 troncs célestes, 12 branches terrestres, règles de '
      + 'l\'année, du mois, du jour et de l\'heure), les deux points Linggui Bafa 灵龟八法 ouverts à chaque double-heure selon le tronc '
      + 'du jour (table entière), les 12 méridiens d\'organes avec leur heure d\'ouverture Zi Wu Liu Zhu et leurs points clés, les 8 '
      + 'vaisseaux extraordinaires et leur point de confluence.',
    versions: [
      version('benshenPage', 'L\'écran et son lexique', [laPage, lexiqueBafa]),
      version('benshenPoint', `Carte du point ${BENSHEN.code} Benshen ${BENSHEN.zh}`, [carte13]),
      version('benshenBazi', `Vrai temps solaire, Quatre Piliers, ${B.TIAN_GAN.length} troncs, ${B.DI_ZHI.length} branches, `
        + `${B.ORGAN_MERIDIANS.length} méridiens, ${B.EXTRA_VESSELS.length} vaisseaux`,
        [tlt, piliers, troncs, ...fichesTroncs, branches, ...fichesBranches, ...meridiensOrganes, ...vaisseaux, najia]),
      version('benshenBafa', `Linggui Bafa : ${L.BAFA_POINTS.length} points, la règle, ${jours.length * 12} créneaux`,
        [pointsBafa, regleBafa, ...jours]),
    ],
  };
}

// ── cockpit : « La Palette de Lumière — présentation, symbolique & mode d'emploi », l'article, section par section ────────
function paletteDeLumiere() {
  const html = lire('paletteLumiere');
  const un = (h, re, quoi) => { const m = h.match(re); if (!m) throw new Error(`palette de lumière : ${quoi} introuvable`); return m[1]; };
  // le texte reste mot pour mot : les balises disparaissent, les entités sont rendues
  const txt = (h) => (h ?? '').replace(/<[^>]+>/g, '').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&#39;|&rsquo;/g, "'")
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ').trim();
  const corps = html.split('<body')[1].replace(/<(script|style)[\s\S]*?<\/\1>/g, '').replace(/<!--[\s\S]*?-->/g, '');
  const titre = txt(un(corps, /<h1>([\s\S]*?)<\/h1>/, 'le titre'));
  const blocs = (h) => [...h.matchAll(/<(p|ul|blockquote)\b[^>]*>([\s\S]*?)<\/\1>/g)].flatMap(([, balise, dedans]) => {
    if (balise === 'ul') return [...dedans.matchAll(/<li>([\s\S]*?)<\/li>/g)].map((m) => `• ${txt(m[1])}`);
    return [balise === 'blockquote' ? `« ${txt(dedans)} »` : txt(dedans)];
  }).filter(Boolean);
  const entrees = [];
  const sections = [...corps.matchAll(/<section>([\s\S]*?)<\/section>/g)].map(([, sec]) => {
    const numero = txt(un(sec, /<span class="num">([\s\S]*?)<\/span>/, 'le numéro d\'une section'));
    const nom = txt(un(sec, /<h2>([\s\S]*?)<\/h2>/, 'le titre d\'une section').replace(/<span class="num">[\s\S]*?<\/span>/, ''));
    const carte = un(sec, /<div class="card">([\s\S]*)<\/div>/, `le texte de la section ${numero}`);
    const cle = `La Palette de Lumière · ${numero} ${nom}`;
    // une section à sous-titres (le mode d'emploi) : une entrée par sous-titre, en plus de la section
    const parties = carte.split(/<h3>/).slice(1).map((m) => {
      const [h3, suite] = [m.slice(0, m.indexOf('</h3>')), m.slice(m.indexOf('</h3>') + 5)];
      const etiquette = h3.match(/<span class="tag">([\s\S]*?)<\/span>/);
      const sous = txt(h3.replace(/<span class="tag">[\s\S]*?<\/span>/, ''));
      return { cle: `${cle} · ${sous}`, genre: 'partie d\'une section', section: `${numero} ${nom}`,
        ...(etiquette ? { etiquette: txt(etiquette[1]) } : {}), contenu: blocs(suite) };
    });
    const tete = blocs(carte.split(/<h3>/)[0]);
    entrees.push({ cle, genre: 'section de la page', ...(tete.length ? { contenu: tete } : {}),
      ...(parties.length ? { parties: parties.map((x) => x.cle) } : {}) }, ...parties);
    return cle;
  });
  if (sections.length !== 5) throw new Error(`palette de lumière : ${sections.length} sections au lieu de 5`);
  if (entrees.some((e) => !e.contenu?.length && !e.parties?.length)) throw new Error('palette de lumière : une entrée est vide');
  const appel = (classe, quoi) => {
    const b = un(corps, new RegExp(`<div class="${classe}">([\\s\\S]*?)<\\/div>\\s*(?=<div class="cta-alt">|<p class="brand">)`), quoi);
    const lien = b.match(/<a href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/);
    const accroche = b.match(/<div class="alt-kicker">([\s\S]*?)<\/div>/);
    return (accroche ? [txt(accroche[1])] : [])
      .concat([...b.matchAll(/<(h3|p)\b[^>]*>([\s\S]*?)<\/\1>/g)].map((m) => txt(m[2])).filter(Boolean))
      .concat(lien ? [`${txt(lien[2])} ${lien[1]}`] : []);
  };
  const page = {
    cle: 'La Palette de Lumière — présentation, symbolique et mode d\'emploi (l\'article)', genre: 'article du cockpit',
    titre, chapeau: txt(un(corps, /<p class="lede">([\s\S]*?)<\/p>/, 'le chapeau')),
    resume: un(html, /<meta name="description" content="([^"]+)"/, 'la description'),
    ou: 'cockpit.svlbh.com/dettes-akakarm-docs/palette-de-lumiere-presentation.html, relié depuis la page « Articles AkaKarm » du cockpit',
    sections,
  };
  const liens = {
    cle: 'La Palette de Lumière · où l\'ouvrir', genre: 'liens de la page',
    ouvrir_la_palette: appel('cta', 'l\'appel « Ouvrir la palette »'),
    pas_encore_inscrite: appel('cta-alt', 'l\'appel « Pas encore inscrite »'),
    signature: txt(un(corps, /<p class="brand">([\s\S]*?)<\/p>/, 'la signature')),
  };
  return {
    titre: 'La Palette de Lumière — origine, symbolique, mode d\'emploi, dettes akakarmiques (article du cockpit)',
    description: 'L\'article de référence du cockpit sur la Palette de Lumière : son origine en cabinet (palette statique), puis '
      + 'l\'app (2026) et priv.svlbh.com/palette ; l\'ancre bleu marine #000099 et le gradient ancestral ; les trois axes '
      + '(ancestral, rédempteur, pulsionnel) ; le mode d\'emploi (en cabinet, mode simple, mode Grouper, champs Génération, '
      + 'Incarnation, Éclair, Nerfs, Grosseurs, Muscles) ; ce que chaque famille de teintes code d\'une dette akakarmique ; '
      + 'les trois versions de la palette.',
    versions: [version('paletteLumiere', `${sections.length} sections · ${entrees.length - sections.length} parties du mode d'emploi`,
      [page, ...entrees, liens])],
  };
}

// ── cockpit : « SP4 Gongsun et les huit points confluents », l'article, section par section, et le tableau des huit ─────
function sp4Gongsun() {
  const quoi = 'SP4 Gongsun';
  const html = lire('sp4Gongsun');
  const un = (h, re, nom) => { const m = h.match(re); if (!m) throw new Error(`${quoi} : ${nom} introuvable`); return m[1]; };
  // le texte reste mot pour mot : les balises disparaissent, les entités sont rendues
  const txt = (h) => (h ?? '').replace(/<[^>]+>/g, '').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&#39;|&rsquo;/g, "'")
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ').trim();
  const corps = html.split('<body')[1].replace(/<(script|style)[\s\S]*?<\/\1>/g, '').replace(/<!--[\s\S]*?-->/g, '');
  const titre = txt(un(corps, /<h1>([\s\S]*?)<\/h1>/, 'le titre'));
  const blocs = (h) => [...h.matchAll(/<(p|ul)\b[^>]*>([\s\S]*?)<\/\1>/g)].flatMap(([, balise, dedans]) => (balise === 'ul'
    ? [...dedans.matchAll(/<li>([\s\S]*?)<\/li>/g)].map((m) => `• ${txt(m[1])}`) : [txt(dedans)])).filter(Boolean);
  const entrees = [];
  let huit = null;
  const sections = [...corps.matchAll(/<section>([\s\S]*?)<\/section>/g)].map(([, sec]) => {
    const numero = txt(un(sec, /<span class="num">([\s\S]*?)<\/span>/, 'le numéro d\'une section'));
    const nom = txt(un(sec, /<h2>([\s\S]*?)<\/h2>/, 'le titre d\'une section').replace(/<span class="num">[\s\S]*?<\/span>/, ''));
    const carte = un(sec, /<div class="card">([\s\S]*)<\/div>/, `le texte de la section ${numero}`);
    const cle = `SP4 Gongsun · ${numero} ${nom}`;
    const table = carte.match(/<table class="huit">([\s\S]*?)<\/table>/);
    if (table) {
      // le tableau des huit points : une ligne = point, vaisseau, rôle ; le couple couvre deux lignes
      let couple = '';
      const points = [...table[1].matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/g)].slice(1).map(([, tr]) => {
        const cases = [...tr.matchAll(/<td\b([^>]*)>([\s\S]*?)<\/td>/g)].map((m) => ({ attr: m[1], texte: txt(m[2]) }));
        if (cases.length === 4) couple = cases[3].texte;
        if (cases.length < 3) throw new Error(`${quoi} : une ligne du tableau a ${cases.length} cases`);
        return { point: cases[0].texte, vaisseau: cases[1].texte, role: cases[2].texte, couple };
      });
      if (points.length !== 8 || new Set(points.map((p) => p.couple)).size !== 4) {
        throw new Error(`${quoi} : ${points.length} points et ${new Set(points.map((p) => p.couple)).size} couples au lieu de 8 et 4`);
      }
      const autour = carte.replace(/<div class="tablewrap">[\s\S]*?<\/table>\s*<\/div>/, '');
      huit = { cle, points };
      entrees.push({ cle, genre: 'section de l\'article', contenu: blocs(autour),
        les_huit: points.map((p) => `${p.point} — ouvre ${p.vaisseau} — ${p.role} — couple ${p.couple}`) },
      ...points.map((p) => ({ cle: `${p.point} — point confluent de ${p.vaisseau}`, genre: 'point confluent (les huit)',
        ouvre: p.vaisseau, role: p.role, couple: p.couple, section: `${numero} ${nom}` })));
      return cle;
    }
    // une section à sous-titres : une entrée par sous-titre, en plus de la section
    const parties = carte.split(/<h3>/).slice(1).map((m) => {
      const sous = txt(m.slice(0, m.indexOf('</h3>')));
      return { cle: `${cle} · ${sous}`, genre: 'partie d\'une section', section: `${numero} ${nom}`,
        contenu: blocs(m.slice(m.indexOf('</h3>') + 5)) };
    });
    const tete = blocs(carte.split(/<h3>/)[0]);
    entrees.push({ cle, genre: 'section de l\'article', ...(tete.length ? { contenu: tete } : {}),
      ...(parties.length ? { parties: parties.map((x) => x.cle) } : {}) }, ...parties);
    return cle;
  });
  if (sections.length !== 3 || !huit) throw new Error(`${quoi} : ${sections.length} sections (3 attendues, dont le tableau des huit)`);
  if (entrees.some((e) => !e.contenu?.length && !e.parties?.length && !e.ouvre)) throw new Error(`${quoi} : une entrée est vide`);
  const sp4 = huit.points[0];
  if (!/^SP4 Gongsun/.test(sp4.point) || !/Chong Mai/.test(sp4.vaisseau)) throw new Error(`${quoi} : la première ligne n'est plus SP4 / Chong Mai`);
  const page = {
    cle: 'SP4 Gongsun et les huit points confluents (l\'article)', genre: 'article du cockpit',
    titre, chapeau: txt(un(corps, /<p class="lede">([\s\S]*?)<\/p>/, 'le chapeau')),
    ou: 'cockpit.svlbh.com/dettes-akakarm-docs/sp4-gongsun-et-les-huit-points-confluents.html, relié depuis la page '
      + '« Dettes AkaKarm — Articles » du cockpit',
    sources: 'sections 1 et 3 : le texte des volets du décodeur des srotas (cockpit /srotas) ; section 2 : les vaisseaux '
      + 'extraordinaires de la page Benshen (le point ouvert à une heure donnée se lit sur la page Linggui Bafa du cockpit)',
    sections,
    signature: txt(un(corps, /<p class="brand">([\s\S]*?)<\/p>/, 'la signature')),
  };
  return {
    titre: 'SP4 Gongsun et les huit points confluents (article du cockpit)',
    description: 'L\'article du cockpit (Articles AkaKarm) sur SP4 Gongsun (公孫), point Luo de la Rate et point confluent qui '
      + 'ouvre Chong Mai : ses syndromes selon la MTC (Rate et Estomac, Chong Mai, plénitude de la Rate), ses applications '
      + 'cliniques (dyspepsie fonctionnelle, intestin irritable, avec PC6, ST36, SP9) ; et le tableau des huit points '
      + `confluents des vaisseaux extraordinaires, par couples (${[...new Set(huit.points.map((p) => p.couple))].join(', ')}). `
      + 'Cherche « SP4 », « confluents », un point (« KI6 ») ou un vaisseau (« Dai Mai »).',
    versions: [version('sp4Gongsun', `${sections.length} sections · ${huit.points.length} points confluents`, [page, ...entrees])],
  };
}

// ── Livre T5 · Pathologies transgénérationnelles : les chapitres que Patrick a donnés à DiGiSha, tels que priv les publie ──
// Un chapitre = une entrée (sa promesse, ses sections, la suite) + une entrée par section, mot pour mot.
const CHAPITRES_T5 = ['le-sang-ou-la-monade'];   // Partie I · Chapitre 3 (Patrick, 14.12.2026)
async function livreT5() {
  const quoi = 'livre T5';
  const { TOMES } = await module_('livreT5');
  const { niveauExige } = await module_('livreGardes');
  const tome = TOMES.t5;
  if (!tome) throw new Error(`${quoi} : le tome t5 est absent de tomes.ts`);
  const un = (h, re, nom) => { const m = h.match(re); if (!m) throw new Error(`${quoi} : ${nom} introuvable`); return m[1]; };
  const ent = (h) => h.replace(/&quot;/g, '"').replace(/&#x27;|&#39;|&rsquo;/g, "'").replace(/&nbsp;/g, ' ')
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
  const txt = (h) => ent((h ?? '').replace(/<[^>]+>/g, '')).replace(/\s+/g, ' ').trim();
  // ce que le chapitre montre de l'app ou d'un outil, à l'endroit où il le montre
  const encart = (json) => {
    const e = JSON.parse(ent(json));
    // sur priv, l'encart « La leçon, sur priv » mène au programme (texte-de-livre.tsx) ; son nom vient de la base
    if (e.type === 'programme') return `[encart « La leçon, sur priv » : le programme « ${e.slug} » — priv.svlbh.com/programmes/${e.slug}]`;
    if (e.type === 'app') return `[encart : l'app ${e.nom}${e.params?.ecran ? `, écran « ${e.params.ecran} »` : ''}`
      + `${e.params?.geste ? `, geste « ${e.params.geste} »` : ''}]`;
    if (e.type === 'outil') return `[encart : l'outil ${e.nom}${e.params?.mode ? `, mode ${e.params.mode}` : ''}]`;
    if (e.type === 'image') return `[image : ${e.legende ?? e.objet}]`;
    throw new Error(`${quoi} : encart de type inconnu « ${e.type} »`);
  };
  const blocs = (h) => [...h.matchAll(/<(p|ol|ul|blockquote|table|div)\b([^>]*)>([\s\S]*?)<\/\1>/g)].flatMap(([, b, attr, d]) => {
    if (b === 'div') { const j = attr.match(/data-embed="([^"]+)"/); return j ? [encart(j[1])] : []; }
    if (b === 'blockquote') return [`« ${txt(d)} »`];
    if (b === 'ol') return [...d.matchAll(/<li>([\s\S]*?)<\/li>/g)].map((m, i) => `${i + 1}. ${txt(m[1])}`);
    if (b === 'ul') return [...d.matchAll(/<li>([\s\S]*?)<\/li>/g)].map((m) => `• ${txt(m[1])}`);
    if (b === 'table') {
      const lignes = [...d.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map((m) => [...m[1].matchAll(/<t[hd]>([\s\S]*?)<\/t[hd]>/g)].map((c) => txt(c[1])));
      const [tete, ...corps] = lignes;
      return corps.map((l) => `${l[0]} — ${tete.slice(1).map((t, i) => `${t} : ${l[i + 1]}`).join(' ; ')}`);
    }
    return [txt(d)];
  }).filter(Boolean);

  const entrees = [];
  const niveaux = new Set();
  for (const slug of CHAPITRES_T5) {
    const c = tome.chapitres.find((x) => x.slug === slug);
    if (!c) throw new Error(`${quoi} : le chapitre « ${slug} » n'est plus publié`);
    const adresse = `/livres/t5/${slug}`;
    niveaux.add(niveauExige(adresse) ?? 1);
    const [avant, ...secs] = c.html.split(/(?=<h2\b)/);
    const promesse = txt(un(avant, /<p><em>([\s\S]*?)<\/em><\/p>/, `la promesse de « ${slug} »`));
    const sections = secs.map((sec) => {
      const nom = txt(un(sec, /<h2\b[^>]*>([\s\S]*?)<\/h2>/, `un titre de section de « ${slug} »`));
      const corps = sec.replace(/<h2\b[^>]*>[\s\S]*?<\/h2>/, '');
      const fin = corps.lastIndexOf('<hr/>');
      return { nom, contenu: blocs(fin >= 0 ? corps.slice(0, fin) : corps), reste: fin >= 0 ? corps.slice(fin) : '' };
    });
    if (!sections.length || sections.some((x) => !x.contenu.length)) throw new Error(`${quoi} : une section vide dans « ${slug} »`);
    const suite = sections.at(-1).reste.match(/<p><em>([\s\S]*?)<\/em><\/p>/);
    const court = c.titre.replace(/^Partie [IVX]+ · Chapitre \d+ — /, '').replace(/ : .*$/, '');
    entrees.push({
      cle: `T5 · ${c.titre}`, genre: 'chapitre du livre T5', tome: tome.titre,
      ou: `priv.svlbh.com${adresse}`, promesse,
      sections: sections.map((x) => `${court} · ${x.nom}`),
      ...(suite ? { dans_le_prochain_chapitre: txt(suite[1]) } : {}),
    }, ...sections.map((x) => ({ cle: `${court} · ${x.nom}`, genre: 'section d\'un chapitre du livre T5',
      chapitre: `T5 · ${c.titre}`, contenu: x.contenu })));
  }
  if (niveaux.size !== 1 || [...niveaux][0] !== S.livreT5[3]) {
    throw new Error(`${quoi} : la garde du site exige ST${[...niveaux].join('/ST')} ; le stade écrit ici est ST${S.livreT5[3]}`);
  }
  const titres = CHAPITRES_T5.map((s) => tome.chapitres.find((x) => x.slug === s).titre);
  return {
    titre: `Livre T5 · ${tome.titre.replace(/^T5 · /, '')} — ${titres.join(' ; ')}`,
    description: `Le tome 5 tel que priv.svlbh.com/livres/t5 le publie, mot pour mot : ${titres.join(' ; ')}. `
      + 'Le test du chapitre : « Ce cas serait-il explicable par le sang ? » — le sang (le tome 3, les lignées, les '
      + 'générations) ou la monade (la famille d\'âmes, les incarnations, sans lien de sang) ; les trois signes ; les trois '
      + 'cordes (verticale, diagonale, horizontale) ; le réveil et le tracé.',
    versions: [version('livreT5', `${entrees.length} entrées · ${titres.length} chapitre(s)`, entrees)],
  };
}

// ── Soin VIFA — entités familiales : la page de préparation du cockpit (Préparation Soins au Cabinet) ─────────────────
// Les textes viennent du module de la page, tels quels (les verbatims des deux auteurs entiers, avec leurs adresses) ; la
// page donne les titres et les étiquettes. Les vidéos et la capture du tableau restent dans leur seau privé, derrière la
// garde de la page : le savoir porte les verbatims et le relevé du tableau.
async function soinVifaEntitesFamiliales() {
  const quoi = 'soin VIFA entités familiales';
  const page = lire('soinVifaEFPage');
  const un = (texte, re, nom) => { const m = texte.match(re); if (!m) throw new Error(`${quoi} : ${nom} introuvable`); return m[1]; };
  // JSX → texte comme à l'écran : balises et {" "} retirés, blancs ramenés à un, puis les entités rendues
  const jsx = (h) => h.replace(/\{" "\}/g, ' ').replace(/<[^>]+>/g, '').replace(/[ \t\r\n]+/g, ' ').trim()
    .replace(/&rsquo;/g, '’').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&');
  const exige = (code, ou, textes) => {
    for (const t of textes) if (!code.includes(t)) throw new Error(`${quoi} : ${ou} ne dit plus « ${t} »`);
  };
  // la garde et l'ordre de la page : si l'une change, le stade ou le plan du savoir sont à revoir
  exige(page, 'la page', ['await requireProgrammeMyShaman("vifa-entites-familiales");', '<SourceCard source={SOURCE_JOSE}',
    '<SourceCard source={SOURCE_APACHE}', '{TABLEAU_JOSE.horizontal}', '{DEC_ATTRIBUTION_SERIE_EN}',
    '{LECTURE_CE_QUE_JOSE_NE_DIT_PAS}', '{LECTURE_PORTES.gardeFou}', 'POINTS_A_MESURER.map(']);
  const M = await module_('soinVifaEF');
  const { SOIN_VIFA_EF: P, SOURCE_JOSE: J, SOURCE_APACHE: A, TABLEAU_JOSE: T } = M;
  exige(page, 'la page', [`liste verticale 1-${T.listeVerticale.length}`]);

  const titre = jsx(un(page, /<h1[^>]*>([\s\S]*?)<\/h1>/, 'le titre'));
  const chapeau = jsx(un(page, /<\/h1>\s*<p[^>]*>([\s\S]*?)<\/p>/, 'le chapeau'));
  const titres = [...page.matchAll(/<h2[^>]*>([^{}]*?)<\/h2>/g)].map((m) => jsx(m[1]));
  if (titres.length !== 3) throw new Error(`${quoi} : 3 titres de section attendus, ${titres.length} lus`);
  const [titreLecture, titreCoeurs, titrePoints] = titres;
  const releve = jsx(un(page, /<p[^>]*>\s*(Relevé du tableau blanc)\s*<\/p>/, 'l\'étiquette du relevé'));
  const etiquetteDec = jsx(un(page, /<p[^>]*>\s*(⚡[^<]+?)\s*<\/p>/, 'l\'étiquette de la DEC'));
  const etiquetteVerbatim = jsx(un(page, /<summary[^>]*>([\s\S]*?)<\/summary>/, 'l\'étiquette du verbatim'));
  exige(etiquetteVerbatim, 'l\'étiquette du verbatim', ['{source.langue}']);
  const avertissement = jsx(un(page, /Points à MESURER en séance\s*<\/h2>\s*<p[^>]*>([\s\S]*?)<\/p>/, 'l\'avertissement des points'));
  const colonnes = [...page.matchAll(/<th[^>]*>([^<]+)<\/th>/g)].map((m) => jsx(m[1]));
  if (colonnes.length !== 2) throw new Error(`${quoi} : 2 colonnes attendues, ${colonnes.length} lues`);
  const kickoff = un(P.statut, /kickoff (\d{4}-\d\d-\d\d)/, 'la date du kickoff').split('-').reverse().join('.');

  const source = (lettre, s, extra = {}) => ({
    cle: `Source ${lettre} — ${s.auteur} : ${s.titre} (vidéo ${s.langue}, ${s.duree})`,
    genre: 'source vidéo de la page',
    titre: s.titre, auteur: s.auteur, createur: s.adresses.map((a) => `${a.label} — ${a.url}`), langue: s.langue, duree: s.duree,
    ...(s.note ? { note: s.note } : {}),
    ...extra,
    verbatim: { ce_que_c_est: etiquetteVerbatim.replace('{source.langue}', s.langue), texte: s.verbatim },
  });
  const entrees = [
    {
      cle: `${titre} (la page)`, genre: 'page du cockpit', titre, chapeau, statut: P.statut,
      ou: 'cockpit.svlbh.com/soins-cabinet/vifa-entites-familiales — menu « Préparation Soins au Cabinet » du cockpit',
      plan: [`Source A — ${J.auteur} : ${J.titre}`, `Source B — ${A.auteur} : ${A.titre}`, titreLecture, titreCoeurs, titrePoints],
    },
    source('A', J),
    {
      cle: `${releve} de ${J.auteur} — l'horizontal et la liste verticale (1 à ${T.listeVerticale.length})`,
      genre: 'relevé de la page (source A)',
      horizontal: T.horizontal, vertical: T.listeVerticale.map((x, i) => `${i + 1}. ${x}`), partiel: T.partiel,
    },
    source('B', A, { attribution_de_la_serie_en: { etiquette: etiquetteDec, texte: M.DEC_ATTRIBUTION_SERIE_EN } }),
    {
      cle: titreLecture, genre: 'lecture VLBH de la page',
      correspondances: M.CORRESPONDANCES_JOSE_VLBH.map((r) => ({ [colonnes[0]]: r.jose, [colonnes[1]]: r.vlbh })),
      presences_dans_le_vertical: M.LECTURE_CE_QUE_JOSE_NE_DIT_PAS,
    },
    {
      cle: titreCoeurs, genre: 'lecture VLBH de la page',
      image: M.LECTURE_PORTES.image, echos: [...M.LECTURE_PORTES.echos], garde_fou: M.LECTURE_PORTES.gardeFou,
    },
    {
      cle: `${titrePoints} — les ${M.POINTS_A_MESURER.length} points ouverts de la préparation`, genre: 'points à mesurer',
      avertissement, points: M.POINTS_A_MESURER.map((p, i) => `${i + 1}. ${p}`),
    },
  ];
  // une entrée se rend entière : au-delà de la borne du serveur (7 000 car. par recherche), elle serait coupée
  for (const e of entrees)
    if (JSON.stringify(e).length > 6000) throw new Error(`${quoi} : « ${e.cle} » pèse ${JSON.stringify(e).length} car.`);
  return {
    titre: 'Soin VIFA — répercussions spirituelles et médicales de la présence d\'entités familiales (cockpit, Préparation Soins au Cabinet)',
    description: `La page de préparation du soin VIFA (cockpit, lancée le ${kickoff}) : deux sources vidéo citées entières, `
      + `${J.auteur} (neuro-training : le vertical et l'horizontal, son tableau blanc) et la vidéo apache (${A.auteur} : la `
      + 'respiration par le nez, le verrou) ; la lecture VLBH posée par-dessus (le vertical = le canal des VIFA, les présences '
      + `qui y circulent, la porte et le verrou, les 5 portes canoniques) ; les ${M.POINTS_A_MESURER.length} points qui attendent `
      + 'leur mesure en séance.',
    versions: [version('soinVifaEF', `La page : 2 sources vidéo, le relevé du tableau blanc, 2 lectures VLBH, `
      + `${M.POINTS_A_MESURER.length} points à mesurer`, entrees)],
  };
}

// ── Les cartes d'audit : du nombre visé au nombre de combinaisons (gématrie) ───────────────────────────────────────────
// La fonction de l'app (sousEnsembles, inspecteur des cartes d'audit du socle) est COMPILÉE telle quelle, sur les alphabets
// de l'app : elle compte elle-même les combinaisons de chaque total de 1 à 999. Rien n'est recalculé ici.
function gematrieAudit() {
  const code = lire('gemaAudit');
  const un = (re, quoi) => { const m = code.match(re); if (!m) throw new Error(`gématrie : ${quoi} introuvable`); return m[1]; };
  const fonction = un(/\n(    private func sousEnsembles\([\s\S]*?\n    \})\n\n    @ViewBuilder/, 'la fonction sousEnsembles');
  const doc = un(/((?:    \/\/\/.*\n)+)    private func sousEnsembles\(/, 'la note de la fonction')
    .split('\n').map((l) => l.replace(/^\s*\/\/\/ ?/, '')).join('\n').replace(/\n(?!\n)/g, ' ').replace(/ {2,}/g, ' ').trim()
    .split(/\n+/).map((x) => x.trim()).filter(Boolean);
  const sesMots = un(/DEC Patrick 08\.08 : (« taper le nombre[^»]*»)/, 'les mots de Patrick (08.08)')
    .replace(/\s*\n\s*\/\/\s*/g, ' ').replace(/\s+/g, ' ');
  const maxLettres = Number(un(/maxLettres: Int = (\d+)\)/, 'le nombre maximum de lettres'));
  const plafond = Number(un(/trouvees\.count >= (\d+) \{ return \}/, 'le plafond de la recherche'));
  const affichees = Number(un(/Array\(toutes\.prefix\((\d+)\)\)/, 'le nombre affiché'));
  for (const t of ['Text("Nombre visé")', 'combinaison\\(toutes.count > 1 ? "s" : "") pour \\(n)', '· \\(affichees.count) affichées',
    'Sélectionne celles qui matchent — elles s\'ajoutent au ruban de la carte.', 'joined(separator: " + ")'])
    if (!code.includes(t)) throw new Error(`gématrie : l'inspecteur ne dit plus « ${t} »`);
  const scripts = JSON.parse(lire('gemaAlphabets')).sacredScripts;
  if (scripts.length !== 5) throw new Error(`gématrie : ${scripts.length} alphabets au lieu de 5`);
  const GEN = `import Foundation
struct SVLBHSacredGlyph: Codable { let id: String; let glyph: String; let translit: String; let explanation: String; let gematria: Int? }
struct SVLBHSacredScript: Codable { let id: String; let glyphs: [SVLBHSacredGlyph] }
struct Enveloppe: Codable { let sacredScripts: [SVLBHSacredScript] }
${fonction}
let d = try! JSONDecoder().decode(Enveloppe.self, from: try! Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1])))
var sortie: [String: Any] = [:]
for s in d.sacredScripts {
  var comptes: [Int] = []
  for n in 1...999 { comptes.append(sousEnsembles(s.glyphs, cible: n).count) }
  let exemples = [53, 65, 342].map { n in sousEnsembles(s.glyphs, cible: n).prefix(3).map { c in c.map { "\\($0.translit) \\($0.gematria ?? 0)" } } }
  sortie[s.id] = ["comptes": comptes, "exemples": exemples]
}
print(String(data: try! JSONSerialization.data(withJSONObject: sortie, options: [.sortedKeys]), encoding: .utf8)!)
`;
  const dossier = mkdtempSync(join(tmpdir(), 'savoir-gematrie-'));
  writeFileSync(join(dossier, 'main.swift'), GEN);
  execFileSync('swiftc', ['-O', join(dossier, 'main.swift'), '-o', join(dossier, 'gematrie')], { stdio: ['ignore', 'ignore', 'inherit'] });
  const calcul = JSON.parse(execFileSync(join(dossier, 'gematrie'), [chemin('gemaAlphabets')], { encoding: 'utf8' }));
  // le témoin : les nombres de Patrick (30.11 : phénicien 53 → 65 combinaisons, araméen 65 → 86) et celui du code (342 → 139)
  const compte = (id, n) => calcul[id].comptes[n - 1];
  if (compte('phoenician', 53) !== 65 || compte('aramaic', 65) !== 86 || compte('hebrew', 342) !== 139)
    throw new Error('gématrie : la fonction de l\'app ne redonne plus 53 → 65, 65 → 86, 342 → 139');
  const NIVEAU = { famille_ames: "Famille d'Âmes · 25", monade: 'Monade · 625', supra_conscient: 'Supra-conscient collectif · 3125' };
  const valeurs = (s) => s.glyphs.map((g) => g.gematria ?? 0).join(',');
  // des alphabets qui ont les mêmes valeurs ont les mêmes comptes : une table pour eux
  const groupes = [];
  for (const s of scripts) {
    const g = groupes.find((x) => x.valeurs === valeurs(s));
    if (g) g.scripts.push(s); else groupes.push({ valeurs: valeurs(s), scripts: [s] });
  }
  for (const g of groupes) if (g.scripts.some((s) => calcul[s.id].comptes.join() !== calcul[g.scripts[0].id].comptes.join()))
    throw new Error('gématrie : deux alphabets aux mêmes valeurs n\'ont pas les mêmes comptes');
  const regle = {
    cle: 'Gématrie des cartes d\'audit — du nombre visé au nombre de combinaisons (la règle de l\'app)', genre: 'règle de l\'app',
    ou: 'Audit Entités : sur la carte d\'une entité, ouvrir un alphabet sacré, puis taper le « Nombre visé ». Apps (mesuré le 10.12) : '
      + 'Priv 2 de-CH, Patrick Bays Programmes suivis, Ancrage Conscience Classique, Désancrage ; iPhone, iPad, Mac ; pas sur Android.',
    les_mots_de_patrick_08_08: sesMots,
    regle: `toutes les façons d'atteindre le nombre visé en additionnant des lettres DISTINCTES de l'alphabet ouvert (une lettre est posée `
      + `ou ne l'est pas sur une carte), au plus ${maxLettres} lettres ; le nombre de combinaisons possibles est le compte de ces façons. `
      + `La recherche s'arrête à ${plafond} combinaisons (un compte de ${plafond} veut dire « ${plafond} ou plus »). Ordre : moins de lettres `
      + `d'abord, puis la plus grande dernière lettre ; ${affichees} affichées au plus, le compte réel toujours dit (« N combinaisons `
      + `pour n · ${affichees} affichées »). Chaque ligne montre les lettres, l'addition écrite (ex. « 50 + 3 = 53 ») et les translittérations.`,
    nombre_necessaire: 'ce n\'est pas un calcul : parmi les combinaisons possibles, ce sont celles qui matchent radiesthésiquement '
      + '(les mots de Patrick ci-dessus) ; cochées, leurs lettres s\'ajoutent au ruban de la carte, une lettre commune n\'est pas doublée.',
    note_du_code: doc,
    verifie: 'Calculé par la fonction de l\'app le jour de l\'extraction : 53 en phénicien → 65 combinaisons, 65 en araméen → 86 '
      + '(les nombres de Patrick pour z95 et z97, 30.11.2026), 342 → 139 (le nombre cité dans le code).',
    memes_comptes: groupes.map((g) => g.scripts.map((s) => s.label).join(', ')),
  };
  const alphabets = scripts.map((s) => ({
    cle: `Alphabet ${s.label} (cartes d'audit) — la valeur de chaque lettre`, genre: 'alphabet sacré',
    pilier: s.genre === 'F' ? 'féminin (pilier de Binah, nombre à gauche)' : 'masculin (pilier de Chokmah, nombre à droite)',
    libere_au_niveau: NIVEAU[s.niveau] ?? s.niveau,
    lettres: s.glyphs.map((g) => `${g.glyph} ${g.translit} ${g.gematria ?? '—'}${g.explanation ? ' — ' + g.explanation : ''}`),
  }));
  // Une entrée par dizaine de totaux, les totaux ÉCRITS DANS LA CLÉ : la recherche de DiGiSha pèse la clé, et un compte
  // (« → 91 combinaisons ») ne doit pas passer pour le total 91.
  const tables = groupes.flatMap((g) => {
    const noms = g.scripts.map((s) => s.label).join(', ');
    const c = calcul[g.scripts[0].id].comptes;
    return Array.from({ length: 100 }, (_, k) => {
      const totaux = Array.from({ length: 10 }, (_, i) => k * 10 + i).filter((n) => n >= 1);
      return {
        cle: `Combinaisons ${noms.replace(/, /g, ' ')} ${totaux.join(' ')}`, genre: 'table calculée par la fonction de l\'app',
        alphabets: noms,
        comptes: totaux.map((n) => `total ${n} : ${c[n - 1]} combinaison${c[n - 1] > 1 ? 's' : ''}`
          + (c[n - 1] >= plafond ? ` (plafond de la recherche : ${plafond} ou plus)` : '')).join(' · '),
      };
    });
  });
  const exemples = scripts.filter((s) => ['phoenician', 'aramaic', 'hebrew'].includes(s.id)).map((s) => ({
    cle: `Exemples — ${s.label} : les trois premières combinaisons de 53, 65 et 342`, genre: 'exemple calculé par la fonction de l\'app',
    combinaisons: [53, 65, 342].map((n, i) => `${n} (${compte(s.id, n)} combinaisons) : ` + calcul[s.id].exemples[i].map((x) => x.join(' + ')).join(' · ')),
  }));
  return {
    titre: 'Gématrie des cartes d\'audit — le nombre visé, ses combinaisons possibles et les cinq alphabets sacrés',
    description: 'Dans les cartes d\'audit (Audit Entités), le champ « Nombre visé » d\'un alphabet sacré : la règle qui fait passer '
      + 'd\'un total à son nombre de combinaisons possibles (lettres distinctes, au plus 6), le nombre nécessaire (celles qui matchent '
      + 'radiesthésiquement), la valeur de chaque lettre des cinq alphabets (hébreu, grec, syriaque, phénicien, araméen) et le niveau '
      + 'où chacun libère, et la table des combinaisons de chaque total de 1 à 999, calculée par la fonction de l\'app.',
    versions: [version('gemaAudit', `La règle, 3 exemples, les combinaisons des totaux 1 à 999 (${tables.length} dizaines)`, [regle, ...exemples, ...tables]),
      version('gemaAlphabets', `${scripts.length} alphabets sacrés`, alphabets)],
  };
}

// ── Teinte de Couleur de l'Âme : le HSV d'une teinte donne la Hue, donc l'azimut (11.12.2026) ─────────────────────────
// Les fonctions du socle (la couleur HSV et ses lectures, la grille, la lecture d'un HEX par la fiche d'une tuile) sont
// compilées telles quelles et rendent les nombres ; les textes de la feuille sont lus tels qu'ils s'affichent. Les mots de
// Patrick qui ne vivent dans aucune app (11.12) sont écrits ici ; ceux du 13.08, du 14.08 et du 07.11 sont lus dans le code.
const MOTS_11_12 = '« savoir DiGisha, dans audit - les teintes de Couleur de l\'Âme - le HSV d\'une teinte de couleur de l\'Âme '
  + 'donne le Hue donc l\'Azimute. »';
async function teinteCouleurAme() {
  const quoi = 'teinte de Couleur de l\'Âme';
  const feuille = lire('teinteFeuille'), modele = lire('teinteModele'), carte = lire('gemaAudit');
  const un = (code, re, nom) => { const m = code.match(re); if (!m) throw new Error(`${quoi} : ${nom} introuvable`); return m[1]; };
  // un bloc de premier niveau (struct, enum, extension) : de sa première ligne à son accolade fermante, en colonne 0
  const bloc = (code, debut, nom, contient = '') => {
    for (let i = code.indexOf(`\n${debut}`); i >= 0; i = code.indexOf(`\n${debut}`, i + 1)) {
      const fin = code.indexOf('\n}\n', i + 1);
      const b = fin < 0 ? '' : code.slice(i + 1, fin + 2);
      if (b && b.includes(contient)) return b;
    }
    throw new Error(`${quoi} : ${nom} introuvable`);
  };
  const exige = (code, ou, textes) => {
    for (const t of textes) if (!code.includes(t)) throw new Error(`${quoi} : ${ou} ne dit plus « ${t} »`);
  };
  exige(feuille, 'la feuille', ['.navigationTitle("Teinte de Couleur de l\'Âme")', 'Text("L\'ÂME · 1")', 'Text("— réglée en HSV")',
    'BoutonAide(titre: Self.aideCle.titre, texte: Self.aideCle.texte)', 'curseur("Hue", valeur: $hue, borne: 0...360,',
    'affichage: "Azimut \\(Int(round(lecture.azimut)))° · Quadrant \\(lecture.quadrant)"', 'aide: Self.aideAzimut)',
    'curseur("Saturation", valeur: $saturation, borne: 0...1,', 'affichage: "\\(Int(round(saturation * 100))) % · \\(lecture.lecturePurete)"',
    'aide: Self.aideSaturation)', 'curseur("Valeur", valeur: $brightness, borne: 0...1,',
    'affichage: "\\(Int(round(brightness * 100))) % · \\(lecture.lectureLumiere)"', 'aide: Self.aideValeur)',
    'Text("HSV: \\(Int(round(hue))), \\(Int(round(saturation*100)))%, \\(Int(round(brightness*100)))%")',
    'let grilleHSV = SVLBHSoinMatinal.grille(hue: hue, n: pas)', 'let tuiles = grilleHSV.map(\\.hex)',
    // 13.12.2026 (socle 1954a41, QC Patrick sur iPhone) : le titre « Teinte de la Sur-Âme · 25 » disparaît ; au-dessus de la
    // grille, les trois plans dans ses mots, puis ce que fait l'appui long
    'Text("Sur-Âme 25").tag(5)', 'Text("Monade 625").tag(25)', 'Text(Self.lesTroisPlans)', 'Text(Self.phraseAppuiLong)',
    'Label("Prendre cette teinte comme clé"', 'let hsv = hsvDeLaTuile(r: r, g: g, b: b)',
    'teinteInspectee = TeinteInspectee(index: idx, tuiles: tuiles, colonnes: pas, hsv: grilleHSV)',
    'if let e = courante.hsvExact { return (e.hue, e.saturation, e.brightness) }',
    'return hsvDepuis(r: Double(r) / 255, g: Double(g) / 255, b: Double(b) / 255)']);
  // 12.12.2026 : la fiche d'une tuile prend son HSV exact (relire le HEX perdait la Hue d'une tuile grise) — depuis quel socle
  const gitSocle = (...a) => execFileSync('git', ['-C', join(DEV, 'svlbh-socle'), ...a], { encoding: 'utf8' }).trim();
  const [commitExact, jourExact] = gitSocle('log', '-S', 'hsvDeLaTuile', '--reverse', '--format=%h %cs', '--', S.teinteFeuille[1])
    .split('\n')[0].split(' ');
  if (!commitExact) throw new Error(`${quoi} : le commit du socle qui donne le HSV exact d'une tuile est introuvable`);
  const tagExact = gitSocle('tag', '--contains', commitExact, '--sort=version:refname').split('\n')[0] || `le commit ${commitExact}`;
  const jourExactFr = jourExact.split('-').reverse().join('.');
  exige(carte, 'la carte d\'audit', ['Button(card.favori == true ? "⭐" : "☆")', 'Button { showCleChromatique = true } label: {',
    'Image(systemName: "key")', '.help("Teinte de Couleur de l\'Âme")', 'sectionTitle("Teinte de Couleur de l\'Âme")',
    'Label("Enregistrer la clé de « \\(card.template.relation_type) »"']);
  exige(modele, 'le modèle', ['HSVColor(hue: hue, saturation: paire.1, brightness: 1 - paire.0)', 'TRANCHÉ PAR PATRICK le 13.08 : 0,85.']);
  exige(lire('gemaAudit'), 'la carte d\'audit', ['CleChromatiqueSheet(']);
  exige(readFileSync(join(DEV, 'svlbh-socle', 'Sources/SVLBHSocle/UI/Chromatique/PaletteChromatique/MenusMimetiques.swift'), 'utf8'),
    'la Palette chromatique', ['CleChromatiqueSheet(hue: $seance.cleHue', 'sujet: "Teinte de Couleur de l\'Âme"']);
  // les mots de Patrick que le code cite, rejoints là où le commentaire passe à la ligne
  const rejoint = (s) => s.replace(/\s*\n\s*\/\/\/?\s*/g, ' ').replace(/\s+/g, ' ').trim();
  const mots1308 = un(feuille, /DEC Patrick 13\.08, sa formulation exacte :\s*\/\/ (« la clé s'écrit[^»]*»)/, 'la formulation du 13.08');
  const mots0711 = rejoint(un(feuille, /Patrick, 07\.11\.2026 : ce sélecteur (« devrait[^»]*»)/, 'les mots du 07.11'));
  const mots1408 = [...modele.matchAll(/(« oui saturation = pureté de la couleur[^»]*»)/g)].map((m) => rejoint(m[1]));
  if (mots1408.length < 2 || new Set(mots1408).size !== 1) throw new Error(`${quoi} : les mots du 14.08 ne sont plus cités à l'identique`);
  // les bulles ⓘ, telles qu'elles s'affichent (chaîne Swift multiligne : « \ » en fin de ligne colle la ligne suivante)
  const bulle = (nom) => {
    const m = feuille.match(new RegExp(String.raw`private static let ${nom} = \(\n\s*titre: "((?:[^"\\]|\\.)*)",\n\s*texte: """\n([\s\S]*?)\n( *)"""`));
    if (!m) throw new Error(`${quoi} : la bulle ${nom} introuvable`);
    const texte = m[2].split('\n').map((l) => l.slice(Math.min(m[3].length, l.search(/\S|$/)))).join('\n').replace(/\\\n/g, '');
    return { titre: chaineSwift(m[1]), paragraphes: chaineSwift(texte).split(/\n\s*\n/).map((p) => p.replace(/\s*\n\s*/g, ' ').trim()).filter(Boolean) };
  };
  const BULLES = [['aideCle', 'à côté de « L\'ÂME · 1 — réglée en HSV »'], ['aideAzimut', 'à côté du curseur Hue'],
    ['aideSaturation', 'à côté du curseur Saturation'], ['aideValeur', 'à côté du curseur Valeur']].map(([nom, ou]) => ({ ou, ...bulle(nom) }));
  const sens = {};
  for (const m of BULLES[1].paragraphes.join(' ').matchAll(/\b(I{1,3}|IV) de (\d+) à (\d+)° \(([^)]+)\)/g)) sens[m[1]] = { de: +m[2], a: +m[3], sens: m[4] };
  if (Object.keys(sens).join() !== 'I,II,III,IV') throw new Error(`${quoi} : la bulle de l'azimut ne décrit plus les quatre quadrants`);
  // le calcul : les fonctions de l'app, compilées telles quelles
  const blocs = [
    bloc(modele, 'public struct HSVColor: Equatable, Sendable {', 'la couleur HSV'),
    bloc(modele, 'public extension HSVColor {', 'les lectures (azimut, quadrant, pureté, lumière)', 'var azimut: Double'),
    bloc(modele, 'public enum SVLBHLectureChromatique {', 'les seuils et les mots des lectures'),
    bloc(modele, 'public struct SVLBHGrilleCarree: Equatable, Sendable {', 'la grille et sa forme'),
    bloc(modele, 'public enum SVLBHSoinMatinal {', 'le générateur de grille'),
    bloc(lire('teinteVoie'), 'public enum SVLBHVoieEchelle {', 'les paires ordonnées'),
    'private ' + un(feuille, /\n    private (func hsvDepuis\([\s\S]*?\n    \})\n/, 'la lecture d\'un HEX par la fiche d\'une tuile'),
    un(lire('teinteHex'), /\n    public static (func rgb8\([\s\S]*?\n    \})\n/, 'la lecture d\'un HEX en octets'),
  ];
  const GEN = `import Foundation
${blocs.join('\n\n')}

struct Demande: Decodable { let cle: [Double]; let hues: [Double]; let hexes: [String] }
let demande = try! JSONDecoder().decode(Demande.self, from: Data(CommandLine.arguments[1].utf8))
func lecture(_ c: HSVColor) -> [String: Any] {
  ["hue": c.hue, "saturation": c.saturation, "valeur": c.brightness, "hex": c.hex,
   "azimut": c.azimut, "quadrant": c.quadrant, "purete": c.lecturePurete, "lumiere": c.lectureLumiere]
}
// le repli de « Prendre cette teinte comme clé » (et tout son chemin sur un socle plus ancien) : HEX → octets → HSV
func depuisHex(_ hex: String) -> HSVColor? {
  guard let (r, g, b) = rgb8(hex) else { return nil }
  let t = hsvDepuis(r: Double(r) / 255, g: Double(g) / 255, b: Double(b) / 255)
  return HSVColor(hue: t.h, saturation: t.s, brightness: t.v)
}
func relue(_ hex: String) -> [String: Any] {
  guard let c = depuisHex(hex) else { return ["lu": hex] }
  var l = lecture(c); l["lu"] = hex; return l
}
let cle = HSVColor(hue: demande.cle[0], saturation: demande.cle[1], brightness: demande.cle[2])
var sortie: [String: Any] = [
  "cle": lecture(cle), "cle_relue": relue(cle.hex), "hexes": demande.hexes.map(relue),
  "hues": demande.hues.map { h -> [String: Any] in
    let c = HSVColor(hue: h, saturation: 1, brightness: 1)
    return ["hue": h, "azimut": c.azimut, "quadrant": c.quadrant]
  },
  "seuils": [SVLBHLectureChromatique.seuilPurete, SVLBHLectureChromatique.seuilLumiere],
  "lignes": [SVLBHLectureChromatique.Explication.ligneTeinte, SVLBHLectureChromatique.Explication.ligneSaturation,
             SVLBHLectureChromatique.Explication.ligneValeur],
]
for n in [5, 25] {
  let g = SVLBHSoinMatinal.grilleCarree(hue: cle.hue, n: n)
  var sansTeinte = 0, memeAzimut = 0, ecartMax = 0.0, tuileEcart = g.cases[0]
  for c in g.cases {
    guard let l = depuisHex(c.hex), l.saturation > 0 else { sansTeinte += 1; continue }
    if Int(round(l.azimut)) == Int(round(cle.azimut)) { memeAzimut += 1 }
    var d = abs(l.azimut - cle.azimut)
    if d > 180 { d = 360 - d }
    if d > ecartMax { ecartMax = d; tuileEcart = c }
  }
  let grise = g.cases[(n / 2) * n]   // première colonne : Saturation 0
  sortie["grille\\(n)"] = ["colonnes": g.colonnes, "cases": g.cases.count, "meme_hue": g.cases.filter { $0.hue == cle.hue }.count,
    "meme_azimut_exact": g.cases.filter { Int(round($0.azimut)) == Int(round(cle.azimut)) }.count,
    "sans_teinte_dans_le_hex": sansTeinte, "meme_azimut_depuis_le_hex": memeAzimut, "ecart_max": ecartMax,
    "tuile_ecart": lecture(tuileEcart), "tuile_ecart_relue": relue(tuileEcart.hex), "grise": lecture(grise), "grise_relue": relue(grise.hex),
    "libelle": SVLBHSoinMatinal.sessionLabel(for: cle, count: g.cases.count)]
}
print(String(data: try! JSONSerialization.data(withJSONObject: sortie, options: [.sortedKeys]), encoding: .utf8)!)
`;
  const dossier = mkdtempSync(join(tmpdir(), 'savoir-teinte-'));
  writeFileSync(join(dossier, 'main.swift'), GEN);
  execFileSync('swiftc', ['-O', join(dossier, 'main.swift'), '-o', join(dossier, 'teinte')], { stdio: ['ignore', 'ignore', 'inherit'] });
  const { DIRS } = await module_('roseVifa');
  const defaut = (c) => Number(un(carte, new RegExp(String.raw`${c}: composanteCle\(\\\.cle${c[0].toUpperCase()}${c.slice(1)}, defaut: ([\d.]+)\)`), `la clé par défaut d'une carte (${c})`));
  const BORNES = [90, 180, 270, 360];
  const demande = { cle: [defaut('hue'), defaut('saturation'), defaut('brightness')], hues: [...DIRS.map((d) => d.deg), ...BORNES],
    hexes: ['#660033'] };
  const calcul = JSON.parse(execFileSync(join(dossier, 'teinte'), [JSON.stringify(demande)], { encoding: 'utf8' }));
  const c = calcul.cle, quadrantDe = (h) => calcul.hues[demande.hues.indexOf(h)];
  // le témoin : le cas de Patrick (265° → III), les bornes (elles appartiennent au quadrant qui commence), la grille à Hue constante
  if (c.azimut !== 265 || c.quadrant !== 'III' || c.purete !== 'parasitée' || c.lumiere !== 'claire')
    throw new Error(`${quoi} : la clé par défaut ne se lit plus « Azimut 265° · Quadrant III », parasitée, claire`);
  if (BORNES.map((h) => quadrantDe(h).quadrant).join() !== 'II,III,IV,I' || quadrantDe(360).azimut !== 0)
    throw new Error(`${quoi} : les bornes des quadrants ont changé`);
  if (DIRS.some((d, i) => calcul.hues[i].azimut !== d.deg)) throw new Error(`${quoi} : une Hue n'est plus son azimut`);
  if (calcul.seuils.join() !== '0.85,0.85' || !calcul.lignes[1].includes('la pureté de la couleur') || !calcul.lignes[2].includes('le taux de lumière'))
    throw new Error(`${quoi} : les lectures ne disent plus pureté et taux de lumière à 85 %`);
  for (const n of [5, 25]) if (calcul[`grille${n}`].meme_hue !== n * n || calcul[`grille${n}`].meme_azimut_exact !== n * n)
    throw new Error(`${quoi} : la grille ${n * n} ne garde plus la Hue, ou son HSV exact ne rend plus l'azimut de la clé`);
  const fr = (x) => String(Math.round(x * 10) / 10).replace('.', ',');
  const pc = (x) => `${Math.round(x * 100)} %`;
  const ecran = (l) => `« Azimut ${Math.round(l.azimut)}° · Quadrant ${l.quadrant} » · « ${pc(l.saturation)} · ${l.purete} » · « ${pc(l.valeur)} · ${l.lumiere} »`;
  const hsv = (l) => `HSV ${fr(l.hue)}, ${pc(l.saturation)}, ${pc(l.valeur)}`;
  const g25 = calcul.grille25, g5 = calcul.grille5;
  const quadrants = Object.entries(sens).map(([q, s]) => `${q} de ${s.de} à ${s.a}° (${s.sens})`).join(', ');
  const regle = {
    cle: 'Teinte de Couleur de l\'Âme — le HSV d\'une teinte donne la Hue, donc l\'azimut (Audit)', genre: 'règle de l\'app',
    les_mots_de_patrick_11_12: MOTS_11_12,
    ou: 'Audit Entités : dans l\'inspecteur d\'une carte, en haut à droite, la pastille ronde à côté de l\'étoile des favoris (une '
      + 'clé blanche tant qu\'aucune clé n\'est posée) ouvre la feuille « Teinte de Couleur de l\'Âme » ; la section du même nom de '
      + 'l\'inspecteur enregistre la clé (« Enregistrer la clé de « rôle » »). La même feuille s\'ouvre depuis la Palette '
      + 'chromatique. Apps des cartes d\'audit (mesuré le 10.12) : Priv 2 de-CH, Patrick Bays Programmes suivis, Ancrage Conscience '
      + 'Classique, Désancrage ; iPhone, iPad, Mac.',
    regle: 'La clé se pose en HSV, par trois curseurs : Hue (0 à 360), Saturation et Valeur (0 à 100 %). La Hue se lit comme un '
      + 'azimut : le même nombre, ramené entre 0 et 360°, 0° au Nord, l\'angle tournant dans le sens horaire. Sous le curseur Hue, '
      + 'l\'écran écrit « Azimut N° · Quadrant X » ; sous Saturation « N % · pure » ou « parasitée » ; sous Valeur « N % · claire » '
      + `ou « sombre ». Le quadrant suit l'azimut : ${quadrants} ; une borne appartient au quadrant qui commence (90° est en II, `
      + '180° en III, 270° en IV ; 360° est 0°, le Nord, en I).',
    releve: 'En haut de la feuille, quatre lignes décrivent la même couleur : HEX, RGB, HSL, HSV. La ligne HSV est celle des '
      + 'curseurs (« HSV: Hue, Saturation %, Valeur % ») ; HSL partage la Hue, donc l\'azimut, mais pas ses deux autres nombres.',
    exemple: `La clé d'une carte d'audit s'ouvre sur ${hsv(c)} (HEX ${c.hex}) ; l'écran lit ${ecran(c)}. C'est la clé telle que `
      + `Patrick l'écrit le 13.08 : ${mots1308} (« Valeur » a remplacé « V » le même jour).`,
    depuis_une_tuile: '« Prendre cette teinte comme clé », sur la fiche d\'une tuile de la grille, prend le HSV exact de la tuile, '
      + 'donné par la grille : sa Hue est celle de la clé, donc son azimut ne bouge pas, même pour une tuile grise ou noire (socle '
      + `${tagExact}, ${jourExactFr}). La fiche ne relit le HEX en HSV qu'en repli, si la grille ne lui a pas donné la teinte. Une app `
      + 'construite sur un socle plus ancien relit toujours le HEX : une tuile grise ou noire y fait passer la clé à « Azimut '
      + `${Math.round(g25.grise_relue.azimut)}° · Quadrant ${g25.grise_relue.quadrant} ».`,
    depuis_un_hex: 'Un HEX relu en HSV donne sa Hue, donc son azimut. Calculé par l\'app : '
      + `${calcul.hexes.map((l) => `${l.lu} → ${hsv(l)} → ${ecran(l)}`).join(' ; ')} ; `
      + `la clé par défaut, relue depuis son HEX ${c.hex} → ${hsv(calcul.cle_relue)} → « Azimut ${Math.round(calcul.cle_relue.azimut)}° · `
      + `Quadrant ${calcul.cle_relue.quadrant} ».`,
  };
  // les trois plans et l'appui long, tels que la feuille les affiche (socle 1954a41, 13.12.2026)
  const troisPlans = un(feuille, /static let lesTroisPlans = """\n([\s\S]*?)\n\s*"""/, 'les trois plans')
    .split('\n').map((l) => l.trim()).filter(Boolean);
  const appuiLong = chaineSwift(un(feuille, /static let phraseAppuiLong = "((?:[^"\\]|\\.)*)"/, 'la phrase de l\'appui long'));
  const motsTroisPlans = rejoint(un(feuille, /les mots de Patrick \(13\.12\.2026\), mis en trois lignes : (« l'Âme[^»]*»)/, 'les mots du 13.12'));
  if (troisPlans.length !== 3) throw new Error(`${quoi} : les trois plans ne sont plus trois lignes`);
  const grilles = {
    cle: `Les trois plans — ${troisPlans.join(' · ')} — la grille garde la Hue de l'Âme, donc son azimut`, genre: 'règle de l\'app',
    les_mots_de_patrick_07_11: mots0711,
    les_mots_de_patrick_13_12: motsTroisPlans,
    ecran: ['L\'ÂME · 1 — réglée en HSV', 'sélecteur « Sur-Âme 25 » · « Monade 625 »', ...troisPlans, appuiLong],
    regle: 'Toutes les tuiles gardent la Hue de la clé : un seul azimut, un seul quadrant. De gauche à droite, la Saturation monte de '
      + '0 à 100 % ; de haut en bas, la Valeur descend de 100 % à 0. 5 × 5 = 25 tuiles pour la Sur-Âme, 25 × 25 = 625 pour la Monade '
      + '(les paires ordonnées d\'une base de 5, puis de 25 valeurs). Chaque tuile se garde en HEX.',
    calcul: `Calculé par les fonctions de l'app sur la clé par défaut (Hue ${c.hue}) : les ${g5.cases} tuiles de la Sur-Âme et les `
      + `${g25.cases} de la Monade portent toutes la Hue ${c.hue} ; prise comme clé avec son HSV exact (socle ${tagExact}), chacune `
      + `donne « Azimut ${Math.round(c.azimut)}° · Quadrant ${c.quadrant} » (${g25.meme_azimut_exact} sur ${g25.cases}). Relue depuis son `
      + `seul HEX (le repli de la fiche, et le chemin des apps construites sur un socle plus ancien), une tuile de la Monade rend « Azimut `
      + `${Math.round(c.azimut)}° » dans ${g25.meme_azimut_depuis_le_hex} cas sur ${g25.cases} : ${g25.sans_teinte_dans_le_hex} n'ont plus `
      + 'de Hue dans leur HEX (la colonne de gauche, Saturation 0, et la ligne du bas, Valeur 0) et donnent Hue '
      + `${fr(g25.grise_relue.hue)}, « Azimut ${Math.round(g25.grise_relue.azimut)}° · Quadrant ${g25.grise_relue.quadrant} » (exemple : `
      + `${g25.grise.hex}) ; les autres s'écartent au plus de ${fr(g25.ecart_max)}° (la tuile ${hsv(g25.tuile_ecart)}, HEX `
      + `${g25.tuile_ecart.hex}, relue ${hsv(g25.tuile_ecart_relue)}).`,
  };
  const bulles = BULLES.map((b) => ({
    cle: `${b.titre} — bulle ⓘ de la feuille « Teinte de Couleur de l'Âme »`, genre: 'texte de l\'app', ou: b.ou, texte: b.paragraphes,
  }));
  const lectures = {
    cle: 'Les trois lectures d\'une clé — Teinte (azimut, quadrant), Saturation (pureté), Valeur (taux de lumière)',
    genre: 'règle de l\'app (modèle du socle)', lignes: calcul.lignes, les_mots_de_patrick_14_08: mots1408[0],
    seuils: `Saturation à ${pc(calcul.seuils[0])} ou plus : « pure » ; en dessous : « parasitée ». Valeur à ${pc(calcul.seuils[1])} ou `
      + 'plus : « claire » ; en dessous : « sombre ». Seuil tranché par Patrick le 13.08 (0,85).',
  };
  const parQuadrant = Object.entries(sens).map(([q, s]) => ({
    cle: `Quadrant ${q} — Hue de ${s.de} à ${s.a} : azimut de ${s.de}° à ${s.a}° (${s.sens})`, genre: 'table calculée par les fonctions de l\'app',
    directions_de_la_rose: DIRS.filter((d, i) => calcul.hues[i].quadrant === q)
      .map((d) => `Hue ${fr(d.deg)} → azimut ${fr(d.deg)}° → ${d.label} (savoir rose_des_vents, Priv 4 VIFA)`),
    borne: `Hue ${s.a} → ${q === 'IV' ? 'azimut 0°, le Nord, quadrant I' : `quadrant ${quadrantDe(s.a).quadrant}`} : une borne appartient au quadrant qui commence.`,
  }));
  const exemples = {
    cle: 'Exemples — Hue 265 (clé par défaut d\'une carte), #660033, une tuile grise : azimut, quadrant, pureté, taux de lumière',
    genre: 'exemple calculé par les fonctions de l\'app',
    exemples: [`${hsv(c)} (HEX ${c.hex}) → ${ecran(c)}`, ...calcul.hexes.map((l) => `${l.lu} → ${hsv(l)} → ${ecran(l)}`),
      `Hue 360 → azimut ${quadrantDe(360).azimut}°, quadrant ${quadrantDe(360).quadrant} (le Nord)`,
      `Tuile grise ${g25.grise.hex} de la Monade de la Hue ${c.hue} (${hsv(g25.grise)}) : prise comme clé avec son HSV exact → `
        + `« Azimut ${Math.round(g25.grise.azimut)}° · Quadrant ${g25.grise.quadrant} » ; relue depuis son seul HEX → ${hsv(g25.grise_relue)} → `
        + `« Azimut ${Math.round(g25.grise_relue.azimut)}° · Quadrant ${g25.grise_relue.quadrant} »`],
  };
  return {
    titre: 'Teinte de Couleur de l\'Âme (Audit) — le HSV d\'une teinte donne la Hue, donc l\'azimut et son quadrant',
    description: 'Dans les cartes d\'audit (Audit Entités), la feuille « Teinte de Couleur de l\'Âme » : la Hue d\'une teinte (HSV) '
      + 'est son azimut (0° au Nord, sens horaire) et donne son quadrant (I à IV) ; Saturation = pureté (pure ou parasitée), Valeur = '
      + 'taux de lumière (claire ou sombre), seuil 85 % ; les grilles Sur-Âme 25 et Monade 625 gardent la Hue ; les quatre bulles ⓘ ; '
      + 'les directions de la Rose des Vents par quadrant ; des exemples calculés par l\'app.',
    versions: [version('teinteFeuille', `La feuille : la règle, les grilles 25 et 625, les ${bulles.length} bulles ⓘ`, [regle, grilles, ...bulles]),
      version('teinteModele', 'Les lectures calculées : Teinte, Saturation, Valeur ; les 4 quadrants et les 16 directions ; exemples',
        [lectures, ...parQuadrant, exemples])],
  };
}

// ── TECAR post-partum et cicatrices (Clé électro Mac, 13.12.2026) ──────────────────────────────────────────────────
// Les textes sont ceux que la fenêtre affiche, lus dans son code : les Text("…") littéraux, les noms des énumérations
// (cibles, ligaments, vertèbres, muscles et leurs couches), les bornes des curseurs. Rien n'est recopié à la main ; si un
// texte attendu disparaît de l'écran, l'extraction s'arrête et le dit.
function tecar() {
  const quoi = 'TECAR';
  const vue = lire('tecarVue'), abdo = lire('tecarAbdomen');
  const CH = String.raw`"((?:[^"\\]|\\.)*)"`;
  const un = (code, re, nom) => { const m = code.match(re); if (!m) throw new Error(`${quoi} : ${nom} introuvable`); return m[1]; };
  const entre = (code, debut, fin, nom) => {
    const d = code.indexOf(debut), f = d < 0 ? -1 : code.indexOf(fin, d + debut.length);
    if (d < 0 || f < 0) throw new Error(`${quoi} : ${nom} introuvable`);
    return code.slice(d, f);
  };
  const exige = (code, ou, textes) => {
    for (const t of textes) if (!code.includes(t)) throw new Error(`${quoi} : ${ou} ne dit plus « ${t} »`);
  };
  const constante = (nom) => chaineSwift(un(vue, new RegExp(`static let ${nom} = ${CH}`), nom));
  // les paragraphes affichés, dans l'ordre : Text("…") seul, ou (Text("gras").fontWeight(.semibold) + Text("suite"))
  const RE_PARA = new RegExp(String.raw`Text\(${CH}\)\.fontWeight\(\.semibold\)\s*\+\s*Text\(${CH}\)|Text\(${CH}\)`, 'g');
  const paragraphes = (bloc) => [...bloc.matchAll(RE_PARA)]
    .filter((m) => !(m[1] ?? m[3]).includes('\\(') && !(m[2] ?? '').includes('\\('))
    .map((m) => (m[1] !== undefined ? { gras: chaineSwift(m[1]).trim(), texte: chaineSwift(m[2]) } : { texte: chaineSwift(m[3]) }));
  const textes = (bloc) => paragraphes(bloc).map((p) => (p.gras ? `${p.gras} ${p.texte}` : p.texte));
  const casNoms = (bloc) => [...bloc.matchAll(new RegExp(String.raw`case \.(\w+): return ${CH}`, 'g'))]
    .map((m) => ({ id: m[1], nom: chaineSwift(m[2]) }));

  const titre = constante('titre'), zone = constante('zone'), zoneInd = constante('zoneInduction');
  const corps = entre(vue, 'var body: some View {', '// MARK: Radiofréquences', 'le corps de la fenêtre');
  const zones = [...corps.matchAll(new RegExp(String.raw`label: \{\s*Text\((Self\.\w+|${CH})\)`, 'g'))]
    .map((m) => (m[1] === 'Self.zone' ? zone : m[1] === 'Self.zoneInduction' ? zoneInd : chaineSwift(m[2] ?? '')));
  exige(corps, 'le corps de la fenêtre', ['AbdomenBobinesZone()', 'Text("Réglage : \\(Self.libelle(kHz: rfKHz)) · Hi-EMS']);
  if (zones.length !== 4 || zones[2] !== 'Abdomen 3D · bobines' || zones[3] !== 'Cible')
    throw new Error(`${quoi} : les zones de la fenêtre ont changé (${zones.join(' | ')})`);
  const rejoint = (s) => s.replace(/\s*\n\s*\/\/\s*/g, ' ').replace(/\s+/g, ' ').trim();
  const neFaitPas = rejoint(un(vue, /\/\/ (L'écran ne pilote aucun appareil[\s\S]*?\.)\n\n/, 'ce que l\'écran ne fait pas'));

  // Zone 1 : radiofréquences et moyennes fréquences Hi-EMS
  const rf = entre(vue, 'private var radiofrequences', 'private func poserSaisie()', 'les radiofréquences');
  const mf = entre(vue, 'private var moyennesFrequences', '// MARK: Induction', 'les moyennes fréquences Hi-EMS');
  const [rfMin, rfMax] = textes(rf).filter((t) => /Hz$/.test(t));
  if (!rfMin || !rfMax) throw new Error(`${quoi} : les bornes des radiofréquences introuvables`);
  const pasRF = Number(un(vue, /static let rfPas = ([\d.]+)/, 'le pas des radiofréquences'));
  const [hiEMS, ...hiEMSTexte] = textes(mf);
  // Zone 2 : induction du champ conducteur
  const ind = entre(vue, 'private var zoneInductionVue', 'private func poserSaisieInduction()', 'la zone induction');
  const indTextes = textes(ind);
  const [indMin, indMax] = indTextes.filter((t) => /^[\d,]+ kHz$/.test(t));
  const pasInd = Number(un(vue, /static let indPas = ([\d.]+)/, 'le pas de l\'induction'));
  const indParas = paragraphes(ind).filter((p) => p.texte.length > 60);
  if (!indMin || !indMax || indParas.length < 3) throw new Error(`${quoi} : la zone induction n'a plus ses bornes ou ses textes`);
  // Zone 4 : la cible, la planche, les ligaments, les os
  const cibleBloc = entre(vue, 'enum Cible', 'var id', 'les cibles');
  const cibles = [...cibleBloc.matchAll(new RegExp(String.raw`case \w+ = ${CH}`, 'g'))].map((m) => chaineSwift(m[1]));
  const zc = entre(vue, 'private var zoneCible', '/// La planche', 'la zone Cible');
  const [lesions] = textes(zc).filter((t) => t.length > 20);
  exige(zc, 'la zone Cible', ['Text("surface")', 'Text("profondeur ↓")', 'c == .ligaments && cible == .ligaments',
    'c == .os && cible == .os']);
  const plancheSource = constante('plancheSource');
  const plancheImage = un(vue, new RegExp(String.raw`\.accessibilityLabel\(${CH}\)\s*\n\s*\.accessibilityIdentifier\("tecar\.planche"\)`),
    'la planche');
  const ligBloc = entre(vue, 'enum Ligament', 'enum Vertebre', 'les ligaments');
  const ligNoms = casNoms(entre(ligBloc, 'var nom', 'var texte', 'les noms des ligaments'));
  const ligTextes = {};
  for (const m of entre(ligBloc, 'var texte', 'default:', 'les textes des ligaments').matchAll(/case \.(\w+):\s*return \[([\s\S]*?)\n\s*\]/g))
    ligTextes[m[1]] = [...m[2].matchAll(new RegExp(String.raw`\((nil|${CH}),\s*${CH}\)`, 'g'))]
      .map((t) => (t[1] === 'nil' ? { texte: chaineSwift(t[3]) } : { gras: chaineSwift(t[2]).trim(), texte: chaineSwift(t[3]) }));
  const verBloc = entre(vue, 'enum Vertebre', 'static func decoderRF', 'les vertèbres');
  const vertebres = casNoms(verBloc);
  const sacrum = new Set([...un(verBloc, /var sacrum: Bool \{ ([^}]*)\}/, 'le sacrum').matchAll(/\.(\w+)/g)].map((m) => m[1]));
  const osVue = entre(vue, 'private var osVue', '/// Une ligne', 'la vue des os');
  const [titreSacrum, titreCoccyx] = textes(osVue);
  if (ligNoms.length < 1 || vertebres.length < 1 || !titreSacrum || !titreCoccyx || cibles.length !== 4)
    throw new Error(`${quoi} : les ligaments, les vertèbres ou les cibles ne se lisent plus`);
  exige(vue, 'la ligne d\'un ligament ou d\'une vertèbre', ['ligneRF(ident: "tecar.ligament.\\(l.id)"', 'ligneRF(ident: "tecar.os.\\(v.id)"',
    'in: Self.rfMin...Self.rfMax, step: Self.rfPas']);

  // Abdomen 3D : les muscles par couche, l'intensité du champ par muscle
  const coucheNoms = Object.fromEntries(casNoms(entre(abdo, 'enum Couche', 'let id: String', 'les couches')).map((c) => [c.id, c.nom]));
  const paires = [...entre(abdo, 'let paires:', 'var l: [MuscleBobine]', 'les muscles')
    .matchAll(new RegExp(String.raw`\(${CH}, ${CH}, \.(\w+)\)`, 'g'))].map((m) => ({ nom: chaineSwift(m[2]), couche: m[3] }));
  const seuls = [...entre(abdo, 'var l: [MuscleBobine]', 'return l', 'les muscles seuls')
    .matchAll(new RegExp(String.raw`l\.append\(MuscleBobine\(id: "\w+", nom: ${CH}, couche: \.(\w+)`, 'g'))]
    .map((m) => ({ nom: chaineSwift(m[1]), couche: m[2] }));
  exige(abdo, 'l\'abdomen 3D', ['nom: "\\(nom) · gauche"', 'nom: "\\(nom) · droit"', 'Toggle("Bobine"', 'in: 0...100, step: 1',
    'b[m.id] = oui ? (b[m.id] ?? 50) : nil', 'Text("Intensité du champ magnétique")']);
  if (!paires.length) throw new Error(`${quoi} : la liste des muscles ne se lit plus`);
  const parCouche = Object.entries(coucheNoms).map(([id, nom]) => ({
    couche: nom,
    muscles: [...paires.filter((p) => p.couche === id).map((p) => `${p.nom} (gauche et droit)`),
      ...seuls.filter((p) => p.couche === id).map((p) => p.nom)],
  })).filter((c) => c.muscles.length);
  const nMuscles = paires.length * 2 + seuls.length;
  const modeEmploi = un(abdo, /Text\("(Clic sur un muscle[^"]*)"\)/, 'le mode d\'emploi de l\'abdomen');
  const couchesMontrees = un(abdo, /Text\("(Couches montrées à partir de)"\)/, 'le choix des couches');
  const credits = un(abdo, /Text\("(Modèle 3D : Z-Anatomy[^"]*)"\)/, 'les crédits du modèle');
  const corpsMasculin = un(abdo, /\/\/ [^\n]*?(Le modèle est un corps masculin \(BodyParts3D\) : [^\n]*)/, 'la note du modèle');

  const plage = (a, b, pas, unite) => `de ${a} à ${b}, par pas de ${String(pas).replace('.', ',')} ${unite}`;
  const usage = {
    cle: `${titre} — la fenêtre TECAR de la Clé électro Mac (comment lire)`, genre: 'usage',
    texte: `Dans la Clé électro Mac, menu Outils, la fenêtre « ${titre} » montre ${zones.length} zones, dans cet ordre : `
      + `${zones.map((z) => `« ${z} »`).join(', ')}. Sous les zones, une ligne « Réglage : » rappelle le réglage choisi : `
      + 'radiofréquence, Hi-EMS activées ou non, fréquence de l\'induction, nombre de bobines posées, cible.',
    ce_que_l_ecran_ne_fait_pas: neFaitPas,
  };
  const zone1 = {
    cle: `${zone} — radiofréquences ${rfMin} à ${rfMax} et moyennes fréquences Hi-EMS (diathermie)`, genre: 'zone de la fenêtre',
    zone, radiofrequences: { plage: plage(rfMin, rfMax, pasRF, 'kHz'), saisie: un(rf, new RegExp(`TextField\\(${CH}`), 'la saisie') },
    moyennes_frequences: { interrupteur: hiEMS, texte: hiEMSTexte.join(' ') },
  };
  const zone2 = {
    cle: `${zoneInd} — courant électrique alternatif ${indMin} à ${indMax}, Hi-EMS et loi de Faraday`, genre: 'zone de la fenêtre',
    zone: zoneInd, courant: { nom: indTextes[0], plage: plage(indMin, indMax, pasInd, 'kHz'),
      saisie: un(ind, new RegExp(`TextField\\(${CH}`), 'la saisie de l\'induction') },
    paragraphes: indParas.map((p) => (p.gras ? `${p.gras} ${p.texte}` : p.texte)),
  };
  const zoneCible = {
    cle: `Cible — ${cibles.join(', ')} : ${lesions.replace(/\.$/, '').toLowerCase()}`, genre: 'zone de la fenêtre',
    texte: lesions, couches_de_la_surface_vers_la_profondeur: cibles,
    planche: { image: chaineSwift(plancheImage), source: plancheSource },
    sous_la_couche: { [cibles[1]]: `${ligNoms.length} ligaments, chacun avec sa radiofréquence (${plage(rfMin, rfMax, pasRF, 'kHz')}) réglée indépendamment`,
      [cibles[3]]: `${vertebres.length} vertèbres, chacune avec sa radiofréquence (${plage(rfMin, rfMax, pasRF, 'kHz')}) réglée indépendamment` },
  };
  const ligaments = {
    cle: `Ligaments — ${ligNoms.map((l) => l.nom).join(' · ')}`, genre: 'couche « Ligaments » de la cible',
    regle: `Pour chaque ligament, sa radiofréquence ${plage(rfMin, rfMax, pasRF, 'kHz')}, réglée indépendamment (un ligament jamais réglé est à ${rfMin}).`,
    ligaments: ligNoms.map((l) => l.nom),
  };
  const ligamentsTextes = ligNoms.filter((l) => ligTextes[l.id]?.length).map((l) => ({
    cle: `Ligament ${l.nom.charAt(0).toLowerCase()}${l.nom.slice(1)} — le texte sous le ligament`, genre: 'texte d\'un ligament',
    ligament: l.nom, paragraphes: ligTextes[l.id].map((p) => (p.gras ? `${p.gras} ${p.texte}` : p.texte)),
  }));
  const os = {
    cle: `Os — ${titreSacrum} (${vertebres.filter((v) => sacrum.has(v.id)).map((v) => v.nom.split(' · ')[0]).join(', ')}) et `
      + `${titreCoccyx.charAt(0).toLowerCase()}${titreCoccyx.slice(1)} (${vertebres.filter((v) => !sacrum.has(v.id)).map((v) => v.nom.split(' · ')[0]).join(', ')})`,
    genre: 'couche « Os » de la cible',
    regle: `Pour chaque vertèbre, sa radiofréquence ${plage(rfMin, rfMax, pasRF, 'kHz')}, réglée indépendamment comme les ligaments.`,
    [titreSacrum]: vertebres.filter((v) => sacrum.has(v.id)).map((v) => v.nom),
    [titreCoccyx]: vertebres.filter((v) => !sacrum.has(v.id)).map((v) => v.nom),
  };
  const abdomen = {
    cle: `${zones[2]} — ${nMuscles} muscles à équiper d'une bobine Hi-EMS, l'intensité du champ magnétique par muscle`,
    genre: 'zone de la fenêtre', zone: zones[2],
    regle: 'Un clic sur un muscle le choisit ; l\'interrupteur « Bobine » l\'équipe d\'une bobine ; le curseur « Intensité du champ '
      + 'magnétique » règle son intensité, de 0 à 100 %, à 50 % quand la bobine est posée.',
    mode_d_emploi: chaineSwift(modeEmploi), choix_des_couches: couchesMontrees, muscles_par_couche: parCouche,
    le_modele: corpsMasculin, credits: chaineSwift(credits),
  };
  return {
    titre: `TECAR post-partum et cicatrices — troubles fonctionnels et urogynécologiques (Clé électro Mac)`,
    description: `La fenêtre TECAR de la Clé électro Mac (Outils) : « ${zone} » (radiofréquences ${rfMin} à ${rfMax}, moyennes `
      + `fréquences Hi-EMS) ; « ${zoneInd} » (${indMin} à ${indMax}, Hi-EMS, loi de Faraday) ; l'abdomen 3D et ses bobines `
      + `(${nMuscles} muscles, intensité par muscle) ; la cible de la surface vers la profondeur (${cibles.join(', ')}), avec `
      + `${ligNoms.length} ligaments et ${vertebres.length} vertèbres réglés chacun ; la planche de l'articulation sacro-iliaque. `
      + 'L\'écran ne pilote aucun appareil.',
    versions: [
      version('tecarVue', `La fenêtre : ${zones.length} zones, ${ligNoms.length} ligaments, ${vertebres.length} vertèbres`,
        [usage, zone1, zone2, zoneCible, ligaments, ...ligamentsTextes, os]),
      version('tecarAbdomen', `Abdomen 3D · ${nMuscles} muscles à bobine`, [abdomen]),
    ],
  };
}

const savoirs = {
  rose_des_vents: await rose(),
  types_de_lmasc: await lmasc(),
  sephiroth_chromatique: await sephiroth(),
  wu_shen_dynapathomu: await wuShen(),
  hdom_phantom: await hdom(),
  dodecaedre_branches: await dodecaedre(),
  meridiens_vifa: await meridiens(),
  srotas: srotas(),
  programmes_negatifs: programmesNegatifs(),
  cent_dix_hz: centDixHz(),
  energies_parasitaires: energiesParasitaires(),
  enepar: enepar(),
  liberation_pn: liberationPN(),
  heritages_transgenerationnels: await heritages(),
  apres_liberation_bipolarite: await apresBipolarite(),
  montagnes_chateaux_d_eau: montagnes(),
  cle_electro_phases_1_2: cleElectroPhases(),
  cle_electro_phase_4: cleElectroPhase4(),
  benshen_chrono_acupuncture: await benshen(),
  palette_de_lumiere: paletteDeLumiere(),
  sp4_gongsun: sp4Gongsun(),
  livre_t5: await livreT5(),
  soin_vifa_entites_familiales: await soinVifaEntitesFamiliales(),
  gematrie_cartes_audit: gematrieAudit(),
  teinte_couleur_ame: await teinteCouleurAme(),
  tecar_post_partum: tecar(),
};
const texte = JSON.stringify({ genere_par: 'scripts/extraire_savoirs_apps.mjs', savoirs }, null, 1) + '\n';
if (process.argv.includes('--verifier')) {
  let avant = '';
  try { avant = readFileSync(SORTIE, 'utf8'); } catch {}
  console.log(avant === texte ? 'à jour' : 'DIFFÈRE des sources — relancer sans --verifier');
  process.exit(avant === texte ? 0 : 1);
}
writeFileSync(SORTIE, texte);
for (const [id, s] of Object.entries(savoirs))
  console.log(id.padEnd(22), s.versions.map((v) => `ST${v.stade} ${v.entrees.length}`).join(' · '));
console.log(`→ ${SORTIE} (${texte.length} car.)`);
