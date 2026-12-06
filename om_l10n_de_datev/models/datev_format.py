"""DATEV-Format (EXTF, header version 700) writer and checker, pure Python (no ORM).

Column layouts: Buchungsstapel (category 21, format version 13, 125 columns), Debitoren/Kreditoren (category 16,
version 5, 254 columns) and Kontenbeschriftungen (category 20, version 3, 4 columns), with the column headings of
DATEV's public sample files and the field types and lengths of DATEV's public format description. Each column is
(heading, type, length, decimals) with type A = amount, N = number, K = account, D = date, T = text.
"""
import csv
import io
import re
import unicodedata
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

BOOKING_COLUMNS = (
    ('Umsatz (ohne Soll/Haben-Kz)', 'A', 10, 2),
    ('Soll/Haben-Kennzeichen', 'T', 1, 0),
    ('WKZ Umsatz', 'T', 3, 0),
    ('Kurs', 'N', 5, 6),
    ('Basis-Umsatz', 'A', 10, 2),
    ('WKZ Basis-Umsatz', 'T', 3, 0),
    ('Konto', 'K', 9, 0),
    ('Gegenkonto (ohne BU-Schlüssel)', 'K', 9, 0),
    ('BU-Schlüssel', 'T', 4, 0),
    ('Belegdatum', 'D', 8, 0),
    ('Belegfeld 1', 'T', 36, 0),
    ('Belegfeld 2', 'T', 12, 0),
    ('Skonto', 'A', 8, 2),
    ('Buchungstext', 'T', 60, 0),
    ('Postensperre', 'N', 1, 0),
    ('Diverse Adressnummer', 'T', 9, 0),
    ('Geschäftspartnerbank', 'N', 3, 0),
    ('Sachverhalt', 'N', 2, 0),
    ('Zinssperre', 'N', 1, 0),
    ('Beleglink', 'T', 210, 0),
    ('Beleginfo - Art 1', 'T', 20, 0),
    ('Beleginfo - Inhalt 1', 'T', 210, 0),
    ('Beleginfo - Art 2', 'T', 20, 0),
    ('Beleginfo - Inhalt 2', 'T', 210, 0),
    ('Beleginfo - Art 3', 'T', 20, 0),
    ('Beleginfo - Inhalt 3', 'T', 210, 0),
    ('Beleginfo - Art 4', 'T', 20, 0),
    ('Beleginfo - Inhalt 4', 'T', 210, 0),
    ('Beleginfo - Art 5', 'T', 20, 0),
    ('Beleginfo - Inhalt 5', 'T', 210, 0),
    ('Beleginfo - Art 6', 'T', 20, 0),
    ('Beleginfo - Inhalt 6', 'T', 210, 0),
    ('Beleginfo - Art 7', 'T', 20, 0),
    ('Beleginfo - Inhalt 7', 'T', 210, 0),
    ('Beleginfo - Art 8', 'T', 20, 0),
    ('Beleginfo - Inhalt 8', 'T', 210, 0),
    ('KOST1 - Kostenstelle', 'T', 36, 0),
    ('KOST2 - Kostenstelle', 'T', 36, 0),
    ('Kost-Menge', 'N', 12, 4),
    ('EU-Land u. UStID (Bestimmung)', 'T', 15, 0),
    ('EU-Steuersatz (Bestimmung)', 'N', 2, 2),
    ('Abw. Versteuerungsart', 'T', 1, 0),
    ('Sachverhalt L+L', 'N', 3, 0),
    ('Funktionsergänzung L+L', 'N', 3, 0),
    ('BU 49 Hauptfunktionstyp', 'N', 1, 0),
    ('BU 49 Hauptfunktionsnummer', 'N', 2, 0),
    ('BU 49 Funktionsergänzung', 'N', 3, 0),
    ('Zusatzinformation - Art 1', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 1', 'T', 210, 0),
    ('Zusatzinformation - Art 2', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 2', 'T', 210, 0),
    ('Zusatzinformation - Art 3', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 3', 'T', 210, 0),
    ('Zusatzinformation - Art 4', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 4', 'T', 210, 0),
    ('Zusatzinformation - Art 5', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 5', 'T', 210, 0),
    ('Zusatzinformation - Art 6', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 6', 'T', 210, 0),
    ('Zusatzinformation - Art 7', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 7', 'T', 210, 0),
    ('Zusatzinformation - Art 8', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 8', 'T', 210, 0),
    ('Zusatzinformation - Art 9', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 9', 'T', 210, 0),
    ('Zusatzinformation - Art 10', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 10', 'T', 210, 0),
    ('Zusatzinformation - Art 11', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 11', 'T', 210, 0),
    ('Zusatzinformation - Art 12', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 12', 'T', 210, 0),
    ('Zusatzinformation - Art 13', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 13', 'T', 210, 0),
    ('Zusatzinformation - Art 14', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 14', 'T', 210, 0),
    ('Zusatzinformation - Art 15', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 15', 'T', 210, 0),
    ('Zusatzinformation - Art 16', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 16', 'T', 210, 0),
    ('Zusatzinformation - Art 17', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 17', 'T', 210, 0),
    ('Zusatzinformation - Art 18', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 18', 'T', 210, 0),
    ('Zusatzinformation - Art 19', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 19', 'T', 210, 0),
    ('Zusatzinformation - Art 20', 'T', 20, 0),
    ('Zusatzinformation- Inhalt 20', 'T', 210, 0),
    ('Stück', 'N', 8, 0),
    ('Gewicht', 'N', 8, 2),
    ('Zahlweise', 'N', 2, 0),
    ('Forderungsart', 'T', 10, 0),
    ('Veranlagungsjahr', 'N', 4, 0),
    ('Zugeordnete Fälligkeit', 'D', 8, 0),
    ('Skontotyp', 'N', 1, 0),
    ('Auftragsnummer', 'T', 30, 0),
    ('Buchungstyp', 'T', 2, 0),
    ('USt-Schlüssel (Anzahlungen)', 'N', 2, 0),
    ('EU-Land (Anzahlungen)', 'T', 2, 0),
    ('Sachverhalt L+L (Anzahlungen)', 'N', 3, 0),
    ('EU-Steuersatz (Anzahlungen)', 'N', 2, 2),
    ('Erlöskonto (Anzahlungen)', 'K', 9, 0),
    ('Herkunft-Kz', 'T', 2, 0),
    ('Buchungs GUID', 'T', 36, 0),
    ('KOST-Datum', 'D', 8, 0),
    ('SEPA-Mandatsreferenz', 'T', 35, 0),
    ('Skontosperre', 'N', 1, 0),
    ('Gesellschaftername', 'T', 76, 0),
    ('Beteiligtennummer', 'N', 4, 0),
    ('Identifikationsnummer', 'T', 11, 0),
    ('Zeichnernummer', 'T', 20, 0),
    ('Postensperre bis', 'D', 8, 0),
    ('Bezeichnung SoBil-Sachverhalt', 'T', 30, 0),
    ('Kennzeichen SoBil-Buchung', 'N', 2, 0),
    ('Festschreibung', 'N', 1, 0),
    ('Leistungsdatum', 'D', 8, 0),
    ('Datum Zuord. Steuerperiode', 'D', 8, 0),
    ('Fälligkeit', 'D', 8, 0),
    ('Generalumkehr (GU)', 'T', 1, 0),
    ('Steuersatz', 'N', 2, 2),
    ('Land', 'T', 2, 0),
    ('Abrechnungsreferenz', 'T', 50, 0),
    ('BVV-Position', 'N', 1, 0),
    ('EU-Land u. UStID (Ursprung)', 'T', 15, 0),
    ('EU-Steuersatz (Ursprung)', 'N', 2, 2),
    ('Abw. Skontokonto', 'K', 8, 0),
)

PARTNER_COLUMNS = (
    ('Konto', 'K', 9, 0),
    ('Name (Adressattyp Unternehmen)', 'T', 50, 0),
    ('Unternehmensgegenstand', 'T', 50, 0),
    ('Name (Adressattyp natürl. Person)', 'T', 30, 0),
    ('Vorname (Adressattyp natürl. Person)', 'T', 30, 0),
    ('Name (Adressattyp keine Angabe)', 'T', 50, 0),
    ('Adressattyp', 'T', 1, 0),
    ('Kurzbezeichnung', 'T', 15, 0),
    ('EU-Land', 'T', 2, 0),
    ('EU-UStID', 'T', 13, 0),
    ('Anrede', 'T', 30, 0),
    ('Titel/Akad. Grad', 'T', 25, 0),
    ('Adelstitel', 'T', 15, 0),
    ('Namensvorsatz', 'T', 14, 0),
    ('Adressart', 'T', 3, 0),
    ('Straße', 'T', 36, 0),
    ('Postfach', 'T', 10, 0),
    ('Postleitzahl', 'T', 10, 0),
    ('Ort', 'T', 30, 0),
    ('Land', 'T', 2, 0),
    ('Versandzusatz', 'T', 50, 0),
    ('Adresszusatz', 'T', 36, 0),
    ('Abweichende Anrede', 'T', 30, 0),
    ('Abw. Zustellbezeichnung 1', 'T', 50, 0),
    ('Abw. Zustellbezeichnung 2', 'T', 36, 0),
    ('Kennz. Korrespondenzadresse', 'N', 1, 0),
    ('Adresse Gültig von', 'D', 8, 0),
    ('Adresse Gültig bis', 'D', 8, 0),
    ('Telefon', 'T', 60, 0),
    ('Bemerkung (Telefon)', 'T', 40, 0),
    ('Telefon GL', 'T', 60, 0),
    ('Bemerkung (Telefon GL)', 'T', 40, 0),
    ('E-Mail', 'T', 60, 0),
    ('Bemerkung (E-Mail)', 'T', 40, 0),
    ('Internet', 'T', 60, 0),
    ('Bemerkung (Internet)', 'T', 40, 0),
    ('Fax', 'T', 60, 0),
    ('Bemerkung (Fax)', 'T', 40, 0),
    ('Sonstige', 'T', 60, 0),
    ('Bemerkung (Sonstige)', 'T', 40, 0),
    ('Bankleitzahl 1', 'T', 8, 0),
    ('Bankbezeichnung 1', 'T', 30, 0),
    ('Bank-Kontonummer 1', 'T', 10, 0),
    ('Länderkennzeichen 1', 'T', 2, 0),
    ('IBAN-Nr. 1', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 1', 'T', 11, 0),
    ('Abw. Kontoinhaber 1', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 1', 'T', 1, 0),
    ('Bankverb 1 Gültig von', 'D', 8, 0),
    ('Bankverb 1 Gültig bis', 'D', 8, 0),
    ('Bankleitzahl 2', 'T', 8, 0),
    ('Bankbezeichnung 2', 'T', 30, 0),
    ('Bank-Kontonummer 2', 'T', 10, 0),
    ('Länderkennzeichen 2', 'T', 2, 0),
    ('IBAN-Nr. 2', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 2', 'T', 11, 0),
    ('Abw. Kontoinhaber 2', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 2', 'T', 1, 0),
    ('Bankverb 2 Gültig von', 'D', 8, 0),
    ('Bankverb 2 Gültig bis', 'D', 8, 0),
    ('Bankleitzahl 3', 'T', 8, 0),
    ('Bankbezeichnung 3', 'T', 30, 0),
    ('Bank-Kontonummer 3', 'T', 10, 0),
    ('Länderkennzeichen 3', 'T', 2, 0),
    ('IBAN-Nr. 3', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 3', 'T', 11, 0),
    ('Abw. Kontoinhaber 3', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 3', 'T', 1, 0),
    ('Bankverb 3 Gültig von', 'D', 8, 0),
    ('Bankverb 3 Gültig bis', 'D', 8, 0),
    ('Bankleitzahl 4', 'T', 8, 0),
    ('Bankbezeichnung 4', 'T', 30, 0),
    ('Bank-Kontonummer 4', 'T', 10, 0),
    ('Länderkennzeichen 4', 'T', 2, 0),
    ('IBAN-Nr. 4', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 4', 'T', 11, 0),
    ('Abw. Kontoinhaber 4', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 4', 'T', 1, 0),
    ('Bankverb 4 Gültig von', 'D', 8, 0),
    ('Bankverb 4 Gültig bis', 'D', 8, 0),
    ('Bankleitzahl 5', 'T', 8, 0),
    ('Bankbezeichnung 5', 'T', 30, 0),
    ('Bank-Kontonummer 5', 'T', 10, 0),
    ('Länderkennzeichen 5', 'T', 2, 0),
    ('IBAN-Nr. 5', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 5', 'T', 11, 0),
    ('Abw. Kontoinhaber 5', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 5', 'T', 1, 0),
    ('Bankverb 5 Gültig von', 'D', 8, 0),
    ('Bankverb 5 Gültig bis', 'D', 8, 0),
    ('Leerfeld', 'T', 1, 0),
    ('Briefanrede', 'T', 100, 0),
    ('Grußformel', 'T', 50, 0),
    ('Kunden-/Lief.-Nr.', 'T', 15, 0),
    ('Steuernummer', 'T', 20, 0),
    ('Sprache', 'N', 2, 0),
    ('Ansprechpartner', 'T', 40, 0),
    ('Vertreter', 'T', 40, 0),
    ('Sachbearbeiter', 'T', 40, 0),
    ('Diverse-Konto', 'N', 1, 0),
    ('Ausgabeziel', 'N', 1, 0),
    ('Währungssteuerung', 'T', 1, 0),
    ('Kreditlimit (Debitor)', 'A', 10, 0),
    ('Zahlungsbedingung', 'N', 3, 0),
    ('Fälligkeit in Tagen (Debitor)', 'N', 3, 0),
    ('Skonto in Prozent (Debitor)', 'N', 2, 2),
    ('Kreditoren-Ziel 1 Tg.', 'N', 2, 0),
    ('Kreditoren-Skonto 1 %', 'N', 2, 2),
    ('Kreditoren-Ziel 2 Tg.', 'N', 2, 0),
    ('Kreditoren-Skonto 2 %', 'N', 2, 2),
    ('Kreditoren-Ziel 3 Brutto Tg.', 'N', 3, 0),
    ('Kreditoren-Ziel 4 Tg.', 'N', 2, 0),
    ('Kreditoren-Skonto 4 %', 'N', 2, 2),
    ('Kreditoren-Ziel 5 Tg.', 'N', 2, 0),
    ('Kreditoren-Skonto 5 %', 'N', 2, 2),
    ('Mahnung', 'N', 1, 0),
    ('Kontoauszug', 'N', 1, 0),
    ('Mahntext 1', 'N', 1, 0),
    ('Mahntext 2', 'N', 1, 0),
    ('Mahntext 3', 'N', 1, 0),
    ('Kontoauszugstext', 'N', 1, 0),
    ('Mahnlimit Betrag', 'A', 5, 2),
    ('Mahnlimit %', 'N', 2, 2),
    ('Zinsberechnung', 'N', 1, 0),
    ('Mahnzinssatz 1', 'N', 2, 2),
    ('Mahnzinssatz 2', 'N', 2, 2),
    ('Mahnzinssatz 3', 'N', 2, 2),
    ('Lastschrift', 'T', 1, 0),
    ('Leerfeld', 'T', 1, 0),
    ('Mandantenbank', 'N', 4, 0),
    ('Zahlungsträger', 'T', 1, 0),
    ('Indiv. Feld 1', 'T', 40, 0),
    ('Indiv. Feld 2', 'T', 40, 0),
    ('Indiv. Feld 3', 'T', 40, 0),
    ('Indiv. Feld 4', 'T', 40, 0),
    ('Indiv. Feld 5', 'T', 40, 0),
    ('Indiv. Feld 6', 'T', 40, 0),
    ('Indiv. Feld 7', 'T', 40, 0),
    ('Indiv. Feld 8', 'T', 40, 0),
    ('Indiv. Feld 9', 'T', 40, 0),
    ('Indiv. Feld 10', 'T', 40, 0),
    ('Indiv. Feld 11', 'T', 40, 0),
    ('Indiv. Feld 12', 'T', 40, 0),
    ('Indiv. Feld 13', 'T', 40, 0),
    ('Indiv. Feld 14', 'T', 40, 0),
    ('Indiv. Feld 15', 'T', 40, 0),
    ('Abweichende Anrede (Rechnungsadresse)', 'T', 30, 0),
    ('Adressart (Rechnungsadresse)', 'T', 3, 0),
    ('Straße (Rechnungsadresse)', 'T', 36, 0),
    ('Postfach (Rechnungsadresse)', 'T', 10, 0),
    ('Postleitzahl (Rechnungsadresse)', 'T', 10, 0),
    ('Ort (Rechnungsadresse)', 'T', 30, 0),
    ('Land (Rechnungsadresse)', 'T', 2, 0),
    ('Versandzusatz (Rechnungsadresse)', 'T', 50, 0),
    ('Adresszusatz (Rechnungsadresse)', 'T', 36, 0),
    ('Abw. Zustellbezeichnung 1 (Rechnungsadresse)', 'T', 50, 0),
    ('Abw. Zustellbezeichnung 2 (Rechnungsadresse)', 'T', 36, 0),
    ('Adresse Gültig von (Rechnungsadresse)', 'D', 8, 0),
    ('Adresse Gültig bis (Rechnungsadresse)', 'D', 8, 0),
    ('Bankleitzahl 6', 'T', 8, 0),
    ('Bankbezeichnung 6', 'T', 30, 0),
    ('Bank-Kontonummer 6', 'T', 10, 0),
    ('Länderkennzeichen 6', 'T', 2, 0),
    ('IBAN-Nr. 6', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 6', 'T', 11, 0),
    ('Abw. Kontoinhaber 6', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 6', 'T', 1, 0),
    ('Bankverb 6 Gültig von', 'D', 8, 0),
    ('Bankverb 6 Gültig bis', 'D', 8, 0),
    ('Bankleitzahl 7', 'T', 8, 0),
    ('Bankbezeichnung 7', 'T', 30, 0),
    ('Bank-Kontonummer 7', 'T', 10, 0),
    ('Länderkennzeichen 7', 'T', 2, 0),
    ('IBAN-Nr. 7', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 7', 'T', 11, 0),
    ('Abw. Kontoinhaber 7', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 7', 'T', 1, 0),
    ('Bankverb 7 Gültig von', 'D', 8, 0),
    ('Bankverb 7 Gültig bis', 'D', 8, 0),
    ('Bankleitzahl 8', 'T', 8, 0),
    ('Bankbezeichnung 8', 'T', 30, 0),
    ('Bank-Kontonummer 8', 'T', 10, 0),
    ('Länderkennzeichen 8', 'T', 2, 0),
    ('IBAN-Nr. 8', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 8', 'T', 11, 0),
    ('Abw. Kontoinhaber 8', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 8', 'T', 1, 0),
    ('Bankverb 8 Gültig von', 'D', 8, 0),
    ('Bankverb 8 Gültig bis', 'D', 8, 0),
    ('Bankleitzahl 9', 'T', 8, 0),
    ('Bankbezeichnung 9', 'T', 30, 0),
    ('Bank-Kontonummer 9', 'T', 10, 0),
    ('Länderkennzeichen 9', 'T', 2, 0),
    ('IBAN-Nr. 9', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 9', 'T', 11, 0),
    ('Abw. Kontoinhaber 9', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 9', 'T', 1, 0),
    ('Bankverb 9 Gültig von', 'D', 8, 0),
    ('Bankverb 9 Gültig bis', 'D', 8, 0),
    ('Bankleitzahl 10', 'T', 8, 0),
    ('Bankbezeichnung 10', 'T', 30, 0),
    ('Bank-Kontonummer 10', 'T', 10, 0),
    ('Länderkennzeichen 10', 'T', 2, 0),
    ('IBAN-Nr. 10', 'T', 34, 0),
    ('Leerfeld', 'T', 1, 0),
    ('SWIFT-Code 10', 'T', 11, 0),
    ('Abw. Kontoinhaber 10', 'T', 70, 0),
    ('Kennz. Hauptbankverb. 10', 'T', 1, 0),
    ('Bankverb 10 Gültig von', 'D', 8, 0),
    ('Bankverb 10 Gültig bis', 'D', 8, 0),
    ('Nummer Fremdsystem', 'T', 15, 0),
    ('Insolvent', 'N', 1, 0),
    ('SEPA-Mandatsreferenz 1', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 2', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 3', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 4', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 5', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 6', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 7', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 8', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 9', 'T', 35, 0),
    ('SEPA-Mandatsreferenz 10', 'T', 35, 0),
    ('Verknüpftes OPOS-Konto', 'K', 9, 0),
    ('Mahnsperre bis', 'D', 8, 0),
    ('Lastschriftsperre bis', 'D', 8, 0),
    ('Zahlungssperre bis', 'D', 8, 0),
    ('Gebührenberechnung', 'N', 1, 0),
    ('Mahngebühr 1', 'N', 2, 2),
    ('Mahngebühr 2', 'N', 2, 2),
    ('Mahngebühr 3', 'N', 2, 2),
    ('Pauschalenberechnung', 'N', 1, 0),
    ('Verzugspauschale 1', 'N', 3, 2),
    ('Verzugspauschale 2', 'N', 3, 2),
    ('Verzugspauschale 3', 'N', 3, 2),
    ('Alternativer Suchname', 'T', 50, 0),
    ('Status', 'N', 1, 0),
    ('Anschrift manuell geändert (Korrespondenzadresse)', 'N', 1, 0),
    ('Anschrift individuell (Korrespondenzadresse)', 'T', 306, 0),
    ('Anschrift manuell geändert (Rechnungsadresse)', 'N', 1, 0),
    ('Anschrift individuell (Rechnungsadresse)', 'T', 306, 0),
    ('Fristberechnung bei Debitor', 'N', 1, 0),
    ('Mahnfrist 1', 'N', 3, 0),
    ('Mahnfrist 2', 'N', 3, 0),
    ('Mahnfrist 3', 'N', 3, 0),
    ('Letzte Frist', 'N', 3, 0),
)

ACCOUNT_COLUMNS = (
    ('Konto', 'K', 9, 0),
    ('Kontobeschriftung', 'T', 40, 0),
    ('SprachId', 'T', 5, 0),
    ('Kontenbeschriftung lang', 'T', 300, 0),
)

# Header: (category, format name, format version) per file kind
FORMATS = {
    'booking': (21, 'Buchungsstapel', 13, BOOKING_COLUMNS),
    'partner': (16, 'Debitoren/Kreditoren', 5, PARTNER_COLUMNS),
    'account': (20, 'Kontenbeschriftungen', 3, ACCOUNT_COLUMNS),
}
MAX_BOOKING_ROWS = 99999

# Rules of the format description for the header fields (31 fields)
HEADER_RULES = (
    ('Kennzeichen', r'^"(EXTF|DTVF)"$'),
    ('Versionsnummer', r'^700$'),
    ('Formatkategorie', r'^(16|20|21|46|48|65)$'),
    ('Formatname', r'^"(Buchungsstapel|Wiederkehrende Buchungen|Debitoren/Kreditoren|Kontenbeschriftungen|'
                   r'Zahlungsbedingungen|Diverse Adressen)"$'),
    # The published rule lists 2|4|5|13 while its own table gives 3 for Kontenbeschriftungen: 3 is accepted too.
    ('Formatversion', r'^(2|3|4|5|13)$'),
    ('Erzeugt am', r'^20\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(2[0-3]|[01]\d)[0-5]\d[0-5]\d{4}$'),
    ('Importiert', r'^$'),
    ('Herkunft', r'^"\w{0,2}"$'),
    ('Exportiert von', r'^"\w{0,25}"$'),
    ('Importiert von', r'^"\w{0,25}"$'),
    ('Beraternummer', r'^(\d{4,6}|\d{7})$'),
    ('Mandantennummer', r'^\d{1,5}$'),
    ('WJ-Beginn', r'^20\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$'),
    ('Sachkontenlänge', r'^[4-8]$'),
    ('Datum von', r'^(20\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01]))?$'),
    ('Datum bis', r'^(20\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01]))?$'),
    ('Bezeichnung', r'^"[\w.\-/ ]{0,30}"$'),
    ('Diktatkürzel', r'^"([A-Z]{2}){0,2}"$'),
    ('Buchungstyp', r'^[12]?$'),
    ('Rechnungslegungszweck', r'^(0|30|40|50|64)?$'),
    ('Festschreibung', r'^(0|1)?$'),
    ('WKZ', r'^"([A-Z]{3})?"$'),
    ('Reserviert', r'^$'),
    ('Derivatskennzeichen', r'^""$'),
    ('Reserviert', r'^$'),
    ('Reserviert', r'^$'),
    ('Sachkontenrahmen', r'^"(\d{2}){0,2}"$'),
    ('ID der Branchenlösung', r'^\d{0,4}$'),
    ('Reserviert', r'^$'),
    ('Reserviert', r'^""$'),
    ('Anwendungsinformation', r'^".{0,16}"$'),
)

_DATE8 = r'((0[1-9]|[12]\d|3[01])(0[1-9]|1[0-2])20\d{2})'
# Rules of the format description for single Buchungsstapel columns (1-based); the other columns are checked by
# their type and length.
BOOKING_RULES = {
    1: r'^(?!0{1,10},00)\d{1,10},\d{2}$',
    2: r'^"(S|H)"$',
    3: r'^"([A-Z]{3})?"$',
    7: r'^(?!0{1,9}$)\d{1,9}$',
    8: r'^(?!0{1,9}$)\d{1,9}$',
    # The published rule asks for four digits; DATEV keeps the shorter keys valid (the Community tax field holds
    # "3", "9", ...), so one to four digits are accepted.
    9: r'^"(\d{1,4})?"$',
    10: r'^\d{4}$',
    11: r'^"[A-Za-z0-9_$&%*+\-/]{0,36}"$',
    12: r'^"[A-Za-z0-9_$&%*+\-/]{0,36}"$',
    14: r'^".{0,60}"$',
    40: r'^".{0,15}"$',
    114: r'^(0|1)?$',
    115: r'^(%s)?$' % _DATE8,
    116: r'^(%s)?$' % _DATE8,
    117: r'^(%s)?$' % _DATE8,
}
PARTNER_RULES = {
    1: r'^(?!0{1,9}$)\d{1,9}$',
    7: r'^"\d?"$',
    9: r'^"[A-Z]{0,2}"$',
    15: r'^"\w{0,3}"$',
    18: r'^"\d{0,10}"$',
    20: r'^"([A-Z]{2})?"$',
    49: r'^"\d?"$',
}
ACCOUNT_RULES = {
    1: r'^(?!0{1,9}$)\d{1,9}$',
    3: r'^"(de-DE|en-GB)?"$',
}
RULES = {'booking': BOOKING_RULES, 'partner': PARTNER_RULES, 'account': ACCOUNT_RULES}
# Columns that must be filled
NECESSARY = {'booking': (1, 2, 7, 8, 10), 'partner': (1,), 'account': (1,)}

BELEGFELD_RE = re.compile(r'[^A-Za-z0-9_$&%*+\-/]')
TEXT_WORD_RE = re.compile(r'[^\w]')


def column_index(kind, heading):
    """ 1-based position of a column heading (unique headings only). """
    columns = FORMATS[kind][3]
    found = [index for index, column in enumerate(columns, 1) if column[0] == heading]
    if len(found) != 1:
        raise KeyError(heading)
    return found[0]


def amount(value, decimals=2):
    """ Positive amount with a decimal comma and no thousands separator: 1234,50 """
    quant = Decimal(1).scaleb(-decimals)
    number = abs(Decimal(str(value))).quantize(quant, rounding=ROUND_HALF_UP)
    return ('{:.%df}' % decimals).format(number).replace('.', ',')


def ddmm(date):
    return date.strftime('%d%m')


def ddmmyyyy(date):
    return date.strftime('%d%m%Y') if date else ''


def belegfeld(value):
    """ Belegfeld 1/2 may only hold letters, digits and $ & % * + - / (36 characters): other characters become -. """
    value = unicodedata.normalize('NFKD', value or '').encode('ascii', 'ignore').decode()
    return BELEGFELD_RE.sub('-', value)[:36]


def word(value, size):
    """ Header fields that only take word characters (Exportiert von). """
    return TEXT_WORD_RE.sub('', value or '')[:size]


def clean_text(value, size):
    """ Text without control characters, cut to the column length. """
    value = ' '.join(str(value or '').split())
    return value[:size].rstrip()


def header(kind, values):
    """ The 31 fields of line 1. ``values``: consultant, client, fy_start, account_length, date_from, date_to,
    label, locked, currency, chart, user, created (datetime). Dates of the period only for bookings. """
    category, name, version, _columns = FORMATS[kind]
    created = values.get('created') or datetime.now()
    stamp = created.strftime('%Y%m%d%H%M%S') + '%03d' % (created.microsecond // 1000)
    booking = kind == 'booking'
    fields = [
        '"EXTF"', '700', str(category), '"%s"' % name, str(version), stamp, '', '"RE"',
        '"%s"' % word(values.get('user'), 25), '""',
        str(values['consultant']), str(values['client']), values['fy_start'].strftime('%Y%m%d'),
        str(values['account_length']),
        values['date_from'].strftime('%Y%m%d') if booking else '',
        values['date_to'].strftime('%Y%m%d') if booking else '',
        '"%s"' % (re.sub(r'[^\w.\-/ ]', '', values.get('label') or '')[:30] if booking else ''),
        '""',
        '1' if booking else '',
        '0' if booking else '',
        ('1' if values.get('locked') else '0') if booking else '',
        '"%s"' % (values.get('currency') or 'EUR') if booking else '""',
        '', '""', '', '',
        '"%s"' % (values.get('chart') or ''),
        '', '', '""', '""',
    ]
    return fields


def _quote(value):
    return '"%s"' % value.replace('"', '""')


def render(kind, header_fields, rows):
    """ CSV text (CRLF) of a file: header, column headings, rows. A row is a dict {1-based column: value};
    text columns are quoted (also when empty), other columns written as given. """
    columns = FORMATS[kind][3]
    lines = [';'.join(header_fields), ';'.join(column[0] for column in columns)]
    for row in rows:
        cells = []
        for index, (_heading, ctype, length, _decimals) in enumerate(columns, 1):
            value = row.get(index)
            if ctype == 'T':
                cells.append(_quote(clean_text(value, length) if value not in (None, False) else ''))
            else:
                cells.append('' if value in (None, False) else str(value))
        lines.append(';'.join(cells))
    return '\r\n'.join(lines) + '\r\n'


def encode(text, encoding):
    """ Bytes in the chosen character set: Windows-1252 (DATEV default) or UTF-8 with byte order mark.
    Returns (bytes, replaced characters): characters Windows-1252 cannot hold are written as their closest
    ASCII form, else '?'. """
    if encoding == 'utf-8':
        return b'\xef\xbb\xbf' + text.encode('utf-8'), []
    replaced = []
    out = []
    for char in text:
        try:
            out.append(char.encode('cp1252'))
        except UnicodeEncodeError:
            ascii_form = unicodedata.normalize('NFKD', char).encode('ascii', 'ignore') or b'?'
            out.append(ascii_form)
            replaced.append(char)
    return b''.join(out), replaced


def split_line(line):
    """ Fields of a line, keeping the quotes (the checker needs to know which fields were quoted). """
    fields = []
    current = []
    quoted = False
    i = 0
    while i < len(line):
        char = line[i]
        if quoted:
            if char == '"':
                if i + 1 < len(line) and line[i + 1] == '"':
                    current.append('""')
                    i += 2
                    continue
                quoted = False
            current.append(char)
        elif char == '"':
            quoted = True
            current.append(char)
        elif char == ';':
            fields.append(''.join(current))
            current = []
        else:
            current.append(char)
        i += 1
    fields.append(''.join(current))
    return fields


def _type_rule(ctype, length, decimals):
    if ctype == 'T':
        return r'^"(?:[^"]|""){0,%d}"$' % length
    if ctype == 'A':
        return r'^(\d{1,%d},\d{%d})?$' % (length, decimals) if decimals else r'^\d{0,%d}$' % length
    if ctype == 'N':
        return r'^(\d{1,%d}(,\d{1,%d})?)?$' % (max(length, 1), decimals) if decimals else r'^\d{0,%d}$' % length
    if ctype == 'K':
        return r'^\d{0,9}$'
    if ctype == 'D':
        return r'^(\d{4}|%s)?$' % _DATE8
    return r'^.*$'


def check(content, kind=None):
    """ Check a DATEV-Format file (bytes or text) against the format description: header fields, column
    headings, number of fields per row, types, lengths and the published field rules. Returns a list of
    (line number, column heading, message) and the number of data rows. """
    errors = []
    if isinstance(content, bytes):
        if content.startswith(b'\xef\xbb\xbf'):
            text = content[3:].decode('utf-8')
        else:
            text = content.decode('cp1252')
    else:
        text = content
    if '\r\n' not in text:
        errors.append((1, '', 'Lines must end with CR/LF.'))
    lines = text.split('\r\n')
    if lines and lines[-1] == '':
        lines.pop()
    if len(lines) < 2:
        return [(1, '', 'Header or column headings missing.')], 0
    head = split_line(lines[0])
    if len(head) != len(HEADER_RULES):
        errors.append((1, '', 'The header has %s fields instead of %s.' % (len(head), len(HEADER_RULES))))
    for value, (name, rule) in zip(head, HEADER_RULES):
        if not re.match(rule, value):
            errors.append((1, name, 'Invalid header value %r.' % value))
    if kind is None:
        category = head[2] if len(head) > 2 else ''
        kind = {'21': 'booking', '16': 'partner', '20': 'account'}.get(category)
        if not kind:
            return errors + [(1, 'Formatkategorie', 'Unknown format category %r.' % category)], 0
    category, name, version, columns = FORMATS[kind]
    if len(head) > 4 and (head[2] != str(category) or head[4] != str(version)):
        errors.append((1, 'Formatversion', 'Expected category %s version %s.' % (category, version)))
    headings = lines[1].split(';')
    if headings != [column[0] for column in columns]:
        errors.append((2, '', 'The column headings differ from the format (%s columns expected).' % len(columns)))
    rules = RULES[kind]
    necessary = NECESSARY[kind]
    rows = lines[2:]
    if kind == 'booking' and len(rows) > MAX_BOOKING_ROWS:
        errors.append((3, '', 'More than %s bookings in one file.' % MAX_BOOKING_ROWS))
    for number, line in enumerate(rows, 3):
        values = split_line(line)
        if len(values) != len(columns):
            errors.append((number, '', '%s fields instead of %s.' % (len(values), len(columns))))
            continue
        for index, (value, (heading, ctype, length, decimals)) in enumerate(zip(values, columns), 1):
            if index in necessary and value in ('', '""'):
                errors.append((number, heading, 'Required field is empty.'))
                continue
            if heading == 'Leerfeld':
                rule = r'^("?.?"?)$'
            else:
                rule = rules.get(index) or _type_rule(ctype, length, decimals)
                if kind == 'partner' and ctype == 'N' and value.startswith('"'):
                    # DATEV's own master data files write some number fields in quotes
                    value = value.strip('"')
            if value in ('', '""') and index not in necessary and index not in (2,):
                if ctype == 'T' and value == '':
                    errors.append((number, heading, 'Text fields are written in quotes.'))
                continue
            if not re.match(rule, value):
                errors.append((number, heading, 'Invalid value %r.' % value))
        if kind == 'booking':
            if values[6] and values[6] == values[7]:
                errors.append((number, 'Gegenkonto (ohne BU-Schlüssel)', 'Account and contra account are the same.'))
            if (values[114] == '') != (values[115] == ''):
                errors.append((number, 'Leistungsdatum', 'Leistungsdatum needs Datum Zuord. Steuerperiode.'))
    return errors, len(rows)


def read_rows(content):
    """ Rows of a file as lists of unquoted values (used by tests and the summary). """
    if isinstance(content, bytes):
        content = content[3:].decode('utf-8') if content.startswith(b'\xef\xbb\xbf') else content.decode('cp1252')
    return list(csv.reader(io.StringIO(content, newline=''), delimiter=';', quotechar='"'))
