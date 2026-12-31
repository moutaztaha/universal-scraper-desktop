"""Bilingual Italian & English Contact and Sponsorship Inquiry Assistant."""

from __future__ import annotations

from typing import Any, Dict, Optional


def generate_sponsorship_outreach_email(
    job_title: str,
    company_name: str,
    location: str = "Italia",
    language: str = "IT",  # "IT" or "EN"
    template_type: str = "inquiry",  # "inquiry", "application", "decreto_flussi", "follow_up"
    candidate_profile: Optional[Any] = None,
) -> Dict[str, str]:
    """Generate professional, legally-accurate sponsorship inquiry or application email.

    Clearly states candidate is based in Saudi Arabia, holds Egyptian nationality,
    has 12+ years experience in furniture/CNC, and inquires about legal authorization support.
    """
    candidate_name = getattr(candidate_profile, "full_name", "Senior Furniture Production Manager")
    years_exp = getattr(candidate_profile, "years_experience", 12)
    skills = getattr(
        candidate_profile,
        "skills_tags",
        "PolyBoard 3D, Vectric Aspire, AutoCAD, CNC Programming, Furniture Production Management",
    )

    lang = language.upper()

    if lang == "IT":
        if template_type == "inquiry":
            subject = f"Candidatura & Richiesta di Informazioni: {job_title} — {company_name}"
            body = f"""Gentile Ufficio Risorse Umane / Direzione di {company_name},

Le scrivo in merito alla Vostra posizione aperta per "{job_title}" a {location}.

Sono un professionista senior con oltre {years_exp} anni di comprovata esperienza nella direzione di produzione per l'arredamento su misura, falegnameria industriale e programmazione CNC avanzata ({skills}).

Attualmente risiedo e lavoro in Arabia Saudita (cittadinanza egiziana). Desidero sottoporre il mio profilo alla Vostra attenzione per comprendere se l'azienda valuta candidature internazionali e se vi è la possibilità o disponibilità di procedere con la richiesta di Nulla Osta al lavoro subordinato nell'ambito delle quote previste (es. Decreto Flussi / accordi bilaterali Italia-Egitto).

Ho gestito con successo reparti produttivi complessi, centri di lavoro CNC a 3/4/5 assi e ottimizzazione dei cicli produttivi (PolyBoard 3D, Vectric Aspire, AutoCAD), garantendo riduzione degli scarti e rispetto dei massimi standard qualitativi.

Resto a Vostra completa disposizione per un primo colloquio conoscitivo da remoto e per trasmettere il mio Curriculum Vitae dettagliato.

RingraziandoVi per il tempo e l'attenzione che vorrete dedicarmi, porgo i miei più cordiali saluti.

Distinti saluti,
{candidate_name}
Tel / WhatsApp: [Inserire recapito telefonico]
LinkedIn: [Inserire link profilo]
Residenza attuale: Arabia Saudita (Nazionalità: Egiziana)
"""
        elif template_type == "decreto_flussi":
            subject = f"Manifestazione di interesse & Procedura Decreto Flussi: {job_title}"
            body = f"""Spettabile Direzione / Ufficio del Personale di {company_name},

Con riferimento all'opportunità per la figura di "{job_title}", desidero manifestare il mio forte interesse ad entrare a far parte della Vostra realtà manifatturiera.

In qualità di Responsabile di Produzione e Programmatore CNC con {years_exp} anni di esperienza nel settore legno-arredo ({skills}), seguo con attenzione le normative del Ministero dell'Interno e del Lavoro relative all'ingresso per lavoro subordinato non stagionale (Decreto Flussi). Come cittadino egiziano attualmente residente in Arabia Saudita, rientro tra i paesi prioritari firmatari di accordi di cooperazione migratoria con la Repubblica Italiana.

Qualora la Vostra azienda fosse interessata ad integrare una figura con elevate competenze tecniche e gestionali e fosse disponibile ad avviare la procedura telematica per il Nulla Osta (Sportello Unico per l'Immigrazione - SUI), sarei onorato di approfondire reciprocamente questa opportunità.

Allego sintesi delle mie competenze e resto a disposizione per una videochiamata conoscitiva.

Cordiali saluti,
{candidate_name}
"""
        elif template_type == "follow_up":
            subject = f"Sollecito / Aggiornamento candidatura: {job_title} — {candidate_name}"
            body = f"""Gentile {company_name},

Facendo seguito alla mia precedente candidatura per la posizione di "{job_title}", desideravo rinnovare il mio vivo interesse per la Vostra azienda.

Comprendo i Vostri impegni nella selezione del personale e resto a Vostra disposizione per qualsiasi chiarimento in merito alle mie competenze tecniche ({skills}) o alla fattibilità del percorso autorizzativo per candidati dall'estero.

RingraziandoVi ancora per la disponibilità, auguro buon lavoro.

Cordiali saluti,
{candidate_name}
"""
        else:  # application
            subject = f"Candidatura: {job_title} — Specialista Produzione Arredo & CNC"
            body = f"""Alla cortese attenzione del Responsabile Selezione di {company_name},

Con la presente desidero sottoporre la mia candidatura per la posizione di "{job_title}" presso la Vostra sede di {location}.

Con un percorso di oltre {years_exp} anni nel settore del mobile e dell'arredamento di alta gamma, possiedo competenze approfondite in:
- Direzione e pianificazione della produzione, gestione maestranze e controllo commessa;
- Programmazione e nesting CAD/CAM (PolyBoard 3D, Vectric Aspire, AutoCAD);
- Lavorazioni su macchine CNC a controllo numerico (sezionatura, pantografatura, bordatura).

Attualmente sono operativo in Arabia Saudita e valuto con entusiasmo un trasferimento professionale in Italia, richiedendo supporto aziendale per il rilascio della documentazione autorizzativa di lavoro (Nulla Osta).

In allegato trasmetto il mio CV completo per un Vostro cortese riscontro.

Distinti saluti,
{candidate_name}
"""
    else:  # English
        if template_type == "inquiry":
            subject = f"Inquiry & Application: {job_title} — {company_name}"
            body = f"""Dear Hiring Team at {company_name},

I am writing regarding the open position for "{job_title}" in {location}.

I am a senior manufacturing professional with over {years_exp} years of hands-on leadership in luxury bespoke furniture, industrial joinery, and advanced CNC woodworking ({skills}).

I am currently based in Saudi Arabia (Egyptian nationality). I would like to submit my candidacy and kindly inquire whether {company_name} is open to international applicants who require employer support for an Italian work authorization (such as the Decreto Flussi non-seasonal employment route / bilateral cooperation framework).

Throughout my career, I have managed full factory production cycles, programmed 3/4/5-axis CNC machinery, and optimized CAD/CAM workflows with PolyBoard 3D, Vectric Aspire, and AutoCAD, consistently maximizing output and minimizing material waste.

I would welcome the opportunity to discuss my qualifications via a video call at your convenience.

Thank you very much for your time and consideration.

Sincerely,
{candidate_name}
Current Location: Saudi Arabia | Nationality: Egyptian
"""
        else:
            subject = f"Application: {job_title} — Furniture Production & CNC Specialist"
            body = f"""Dear {company_name} Team,

Please accept my application for the "{job_title}" role in {location}.

With more than {years_exp} years directing furniture manufacturing facilities and programming CNC routers, I bring strong expertise in factory scheduling, manpower leadership, and CAD/CAM engineering ({skills}).

I am currently employed in Saudi Arabia and actively exploring relocation to Italy, which would require employer-assisted work authorization (Nulla Osta).

My resume is ready for your review, and I would be delighted to arrange a brief introductory interview.

Best regards,
{candidate_name}
"""

    return {
        "subject": subject,
        "body": body,
        "language": lang,
        "template_type": template_type,
    }
