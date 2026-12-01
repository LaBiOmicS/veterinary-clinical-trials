"""Report language: number formatting, registry label translations and sentence templates (PT/EN/ES).

Every sentence of the report is one of these templates filled with numbers computed by the plugin; there is no
free writing. Unknown registry labels (e.g. the 113 sub-fields) stay in English, as in the registry.
"""

from __future__ import annotations

from typing import Any

LANGS = ("pt", "en", "es")


# --------------------------------------------------------------------------- numbers
def num(x: float | None, lang: str, nd: int = 1) -> str:
    if x is None:
        return "—"
    if isinstance(x, int) or (isinstance(x, float) and x.is_integer() and nd == 0):
        return f"{int(x):,}".replace(",", " " if lang != "en" else ",").replace("-", "−")
    s = f"{x:,.{nd}f}"
    if lang != "en":
        s = s.replace(",", " ").replace(".", ",")
    return s.replace("-", "−")


def year(x: float | None, lang: str, nd: int = 1) -> str:
    """A (possibly fractional) year: never digit-grouped."""
    if x is None:
        return "—"
    s = f"{x:.{nd}f}" if not float(x).is_integer() or nd else f"{int(x)}"
    return s.replace(".", ",") if lang != "en" else s


def pct(x: float | None, lang: str, nd: int = 1) -> str:
    return "—" if x is None else f"{num(x * 100, lang, nd)}%"


def pp(x: float | None, lang: str) -> str:
    if x is None:
        return "—"
    sign = "+" if x > 0 else ""
    return f"{sign}{num(x, lang, 1)} {UI[lang]['pp']}"


def ci(lo: float | None, hi: float | None, lang: str, nd: int = 1, scale: float = 1.0) -> str:
    if lo is None or hi is None:
        return "—"
    return f"{num(lo * scale, lang, nd)} {UI[lang]['to']} {num(hi * scale, lang, nd)}"


def join(items: list[str], lang: str) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + f" {UI[lang]['and']} " + items[-1]


# --------------------------------------------------------------------------- registry labels
LABELS: dict[str, dict[str, str]] = {
    "pt": {
        "Canine": "cães", "Feline": "gatos", "Equine": "equinos", "Exotics/Wildlife": "exóticos/silvestres",
        "Agricultural animal": "animais de produção",
        "Oncology": "Oncologia", "Neurology/Neurosurgery": "Neurologia/neurocirurgia", "Imaging studies": "Imagem",
        "Internal medicine": "Clínica médica", "Cardiology": "Cardiologia", "Ophthalmology": "Oftalmologia",
        "Behavior": "Comportamento", "Orthopedics": "Ortopedia", "Soft tissue surgery": "Cirurgia de tecidos moles",
        "Equine surgery": "Cirurgia equina", "Genetics": "Genética", "Dermatology": "Dermatologia",
        "Dentistry": "Odontologia", "Anesthesia/Analgesia": "Anestesia/analgesia", "Equine medicine": "Clínica equina",
        "Preventive medicine": "Medicina preventiva",
        "Biologic/Vaccine": "Biológico/vacina", "Device": "Dispositivo", "Other": "Outro", "Drug": "Fármaco",
        "Diagnostic": "Diagnóstico", "Surgery/Other procedure": "Cirurgia/outro procedimento",
        "None - sample collection only": "Nenhuma (só coleta de amostras)",
        "Complementary, alternative medicine": "Medicina complementar/alternativa",
        "Genetic (gene transfer, stem cell, recombinant DNA": "Genética (transferência gênica, células-tronco, DNA recombinante)",
        "Radiation": "Radioterapia", "Dietary/Nutraceutical": "Dieta/nutracêutico",
        "Physical therapy/Rehabilitation": "Fisioterapia/reabilitação",
        "Unfunded": "Sem custeio", "Fully funded after initial screening": "Custeio total após a triagem",
        "Fully funded including initial screening": "Custeio total, incluindo a triagem",
        "Partially funded": "Custeio parcial", "Medication costs included, other costs go to owner":
            "Medicação custeada, demais custos do tutor", "Not specified": "Não especificado",
        "company": "Indústria", "foundation": "Fundação", "government": "Governo", "institution": "Instituição",
        "none": "Nenhum", "not reported": "Não informado",
        "COMPLETED": "Concluído", "RECRUITING": "Recrutando", "SUSPENDED": "Suspenso",
        "COMPLETED_WITH_RESULTS": "Concluído com resultados", "PENDING": "Pendente",
        "yes": "sim", "no": "não", "2+ institutions": "2 ou mais instituições", "1 or none": "1 ou nenhuma",
        "academic": "Acadêmica", "private_practice": "Clínica privada", "corporate_network": "Rede corporativa",
        "cro": "CRO", "nonprofit": "Sem fins lucrativos", "nonprofit_hospital": "Hospital sem fins lucrativos",
        "research_nonprofit": "Pesquisa sem fins lucrativos", "research_consortium": "Consórcio de pesquisa",
        "unresolved": "Não resolvida", "other": "Outro",
        "survival_progression": "Sobrevida/progressão", "tumor_response": "Resposta tumoral",
        "safety": "Segurança", "pain_mobility": "Dor/mobilidade", "quality_of_life": "Qualidade de vida",
        "pharmacokinetics": "Farmacocinética", "biomarker_mechanism": "Biomarcador/mecanismo",
        "clinical_disease": "Doença clínica", "diagnostic": "Diagnóstico", "efficacy_generic": "Eficácia (genérica)",
    },
    "es": {
        "Canine": "perros", "Feline": "gatos", "Equine": "equinos", "Exotics/Wildlife": "exóticos/silvestres",
        "Agricultural animal": "animales de producción",
        "Oncology": "Oncología", "Neurology/Neurosurgery": "Neurología/neurocirugía", "Imaging studies": "Imagen",
        "Internal medicine": "Medicina interna", "Cardiology": "Cardiología", "Ophthalmology": "Oftalmología",
        "Behavior": "Comportamiento", "Orthopedics": "Ortopedia", "Soft tissue surgery": "Cirugía de tejidos blandos",
        "Equine surgery": "Cirugía equina", "Genetics": "Genética", "Dermatology": "Dermatología",
        "Dentistry": "Odontología", "Anesthesia/Analgesia": "Anestesia/analgesia", "Equine medicine": "Medicina equina",
        "Preventive medicine": "Medicina preventiva",
        "Biologic/Vaccine": "Biológico/vacuna", "Device": "Dispositivo", "Other": "Otro", "Drug": "Fármaco",
        "Diagnostic": "Diagnóstico", "Surgery/Other procedure": "Cirugía/otro procedimiento",
        "None - sample collection only": "Ninguna (solo toma de muestras)",
        "Complementary, alternative medicine": "Medicina complementaria/alternativa",
        "Genetic (gene transfer, stem cell, recombinant DNA": "Genética (transferencia génica, células madre, ADN recombinante)",
        "Radiation": "Radioterapia", "Dietary/Nutraceutical": "Dieta/nutracéutico",
        "Physical therapy/Rehabilitation": "Fisioterapia/rehabilitación",
        "Unfunded": "Sin cobertura", "Fully funded after initial screening": "Cobertura total tras el cribado",
        "Fully funded including initial screening": "Cobertura total, incluido el cribado",
        "Partially funded": "Cobertura parcial", "Medication costs included, other costs go to owner":
            "Medicación cubierta, otros costos del propietario", "Not specified": "No especificado",
        "company": "Industria", "foundation": "Fundación", "government": "Gobierno", "institution": "Institución",
        "none": "Ninguno", "not reported": "No informado",
        "COMPLETED": "Completado", "RECRUITING": "Reclutando", "SUSPENDED": "Suspendido",
        "COMPLETED_WITH_RESULTS": "Completado con resultados", "PENDING": "Pendiente",
        "yes": "sí", "no": "no", "2+ institutions": "2 o más instituciones", "1 or none": "1 o ninguna",
        "academic": "Académica", "private_practice": "Clínica privada", "corporate_network": "Red corporativa",
        "cro": "CRO", "nonprofit": "Sin fines de lucro", "nonprofit_hospital": "Hospital sin fines de lucro",
        "research_nonprofit": "Investigación sin fines de lucro", "research_consortium": "Consorcio de investigación",
        "unresolved": "No resuelta", "other": "Otro",
        "survival_progression": "Supervivencia/progresión", "tumor_response": "Respuesta tumoral",
        "safety": "Seguridad", "pain_mobility": "Dolor/movilidad", "quality_of_life": "Calidad de vida",
        "pharmacokinetics": "Farmacocinética", "biomarker_mechanism": "Biomarcador/mecanismo",
        "clinical_disease": "Enfermedad clínica", "diagnostic": "Diagnóstico", "efficacy_generic": "Eficacia (genérica)",
    },
    "en": {
        "Canine": "dogs", "Feline": "cats", "Equine": "horses", "Exotics/Wildlife": "exotics/wildlife",
        "Agricultural animal": "agricultural animals",
        "company": "Industry", "foundation": "Foundation", "government": "Government", "institution": "Institution",
        "none": "None", "not reported": "Not reported",
        "COMPLETED": "Completed", "RECRUITING": "Recruiting", "SUSPENDED": "Suspended",
        "COMPLETED_WITH_RESULTS": "Completed with results", "PENDING": "Pending",
        "2+ institutions": "2 or more institutions", "1 or none": "1 or none",
        "academic": "Academic", "private_practice": "Private practice", "corporate_network": "Corporate network",
        "cro": "CRO", "nonprofit": "Nonprofit", "nonprofit_hospital": "Nonprofit hospital",
        "research_nonprofit": "Research nonprofit", "research_consortium": "Research consortium",
        "unresolved": "Unresolved", "other": "Other",
        "survival_progression": "Survival/progression", "tumor_response": "Tumor response", "safety": "Safety",
        "pain_mobility": "Pain/mobility", "quality_of_life": "Quality of life", "pharmacokinetics": "Pharmacokinetics",
        "biomarker_mechanism": "Biomarker/mechanism", "clinical_disease": "Clinical disease", "diagnostic": "Diagnostic",
        "efficacy_generic": "Efficacy (generic)",
    },
}


def label(x: str, lang: str) -> str:
    return LABELS[lang].get(x, x)


def cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


# --------------------------------------------------------------------------- interface strings
UI: dict[str, dict[str, str]] = {
    "pt": {
        "pp": "p.p.", "to": "a", "and": "e", "ci": "IC 95%", "title": "Cienciometria dos ensaios clínicos veterinários",
        "subtitle": "Registro AVMA de ensaios clínicos veterinários — tema: {topic}",
        "generated": "Gerado em {date} pelo plugin veterinary-clinical-trials {version}; snapshot do registro de {snapshot} "
                     "({n} estudos); resultados {sha}.",
        "toc": "Sumário", "figure": "Figura", "table": "Tabela", "supp": "Tabela suplementar",
        "data_table": "Dados da figura",
        "s_summary": "Resumo", "s_selection": "Seleção dos estudos", "s_production": "Produção ao longo do tempo",
        "s_profile": "Perfil dos estudos", "s_comparisons": "Comparação com o restante do registro",
        "s_funding": "Financiamento", "s_institutions": "Instituições e geografia", "s_investigators": "Investigadores",
        "s_design": "Desenho dos estudos", "s_transparency": "Transparência", "s_networks": "Redes",
        "s_thematic": "Estrutura temática", "s_warnings": "Avisos e limitações", "s_methods": "Métodos e parâmetros",
        "s_references": "Referências metodológicas", "s_annex": "Anexo: estudos incluídos",
        "s_supp": "Material suplementar", "s_related": "Estudos mais próximos no registro",
        "col_label": "Categoria", "col_topic": "Tema", "col_baseline": "Restante do registro",
        "col_diff": "Diferença (IC 95%)", "col_n": "n", "col_studies": "Estudos", "col_share": "% dos estudos",
        "col_name": "Nome", "col_type": "Tipo", "col_state": "Estado", "col_year": "Ano", "col_code": "Código",
        "col_title": "Título", "col_status": "Situação", "col_species": "Espécie", "col_inst": "Instituição responsável",
        "col_cluster": "Cluster", "col_size": "Itens", "col_top": "Itens principais", "col_mean_year": "Ano médio",
        "col_industry": "% indústria", "col_theme": "Tema", "col_quadrant": "Quadrante",
        "col_centrality": "Centralidade", "col_density": "Densidade", "col_term": "Termo",
        "col_q": "Ano (Q1–mediana–Q3)", "col_param": "Parâmetro", "col_value": "Valor", "col_p": "p", "col_q_bh": "q (BH)",
        "col_analysis": "Análise", "col_why": "Proximidade", "col_period": "Período", "col_ci": "IC 95%",
        "col_count": "Contagem", "col_funder": "Financiador", "col_n_items": "n",
        "motor": "motor", "niche": "nicho", "basic": "básico", "emerging_or_declining": "emergente ou em declínio",
        "collaboration": "colaboração entre instituições", "funder_institution": "financiador × instituição",
        "terms": "coocorrência de termos", "network": "Rede", "other_clusters": "demais clusters",
        "incomplete": "ano incompleto", "registry_share": "% do registro", "studies_per_year": "Estudos por ano de início",
        "funder_kind": "financiador", "institution_kind": "instituição",
        "fig_forest": "Diferença em relação ao restante do registro (p.p., IC 95% de Newcombe)",
        "industry": "Indústria", "academic_label": "Acadêmica",
        "why_word": "palavra", "why_species": "mesma espécie",
        "fig_mean_year": "Ano médio de início", "dim": "Dimensão",
    },
    "en": {
        "pp": "pp", "to": "to", "and": "and", "ci": "95% CI", "title": "Scientometrics of veterinary clinical trials",
        "subtitle": "AVMA Veterinary Clinical Trials Registry — topic: {topic}",
        "generated": "Generated on {date} by the veterinary-clinical-trials plugin {version}; registry snapshot of "
                     "{snapshot} ({n} studies); results {sha}.",
        "toc": "Contents", "figure": "Figure", "table": "Table", "supp": "Supplementary table",
        "data_table": "Figure data",
        "s_summary": "Summary", "s_selection": "Study selection", "s_production": "Output over time",
        "s_profile": "Study profile", "s_comparisons": "Comparison with the rest of the registry",
        "s_funding": "Funding", "s_institutions": "Institutions and geography", "s_investigators": "Investigators",
        "s_design": "Study design", "s_transparency": "Transparency", "s_networks": "Networks",
        "s_thematic": "Thematic structure", "s_warnings": "Warnings and limitations", "s_methods": "Methods and parameters",
        "s_references": "Methodological references", "s_annex": "Annex: included studies",
        "s_supp": "Supplementary material", "s_related": "Closest studies in the registry",
        "col_label": "Category", "col_topic": "Topic", "col_baseline": "Rest of registry",
        "col_diff": "Difference (95% CI)", "col_n": "n", "col_studies": "Studies", "col_share": "% of studies",
        "col_name": "Name", "col_type": "Type", "col_state": "State", "col_year": "Year", "col_code": "Code",
        "col_title": "Title", "col_status": "Status", "col_species": "Species", "col_inst": "Lead institution",
        "col_cluster": "Cluster", "col_size": "Items", "col_top": "Main items", "col_mean_year": "Mean year",
        "col_industry": "% industry", "col_theme": "Theme", "col_quadrant": "Quadrant",
        "col_centrality": "Centrality", "col_density": "Density", "col_term": "Term",
        "col_q": "Year (Q1–median–Q3)", "col_param": "Parameter", "col_value": "Value", "col_p": "p", "col_q_bh": "q (BH)",
        "col_analysis": "Analysis", "col_why": "Proximity", "col_period": "Period", "col_ci": "95% CI",
        "col_count": "Count", "col_funder": "Funder", "col_n_items": "n",
        "motor": "motor", "niche": "niche", "basic": "basic", "emerging_or_declining": "emerging or declining",
        "collaboration": "institutional collaboration", "funder_institution": "funder × institution",
        "terms": "term co-occurrence", "network": "Network", "other_clusters": "other clusters",
        "incomplete": "incomplete year", "registry_share": "% of registry", "studies_per_year": "Studies by start year",
        "funder_kind": "funder", "institution_kind": "institution",
        "fig_forest": "Difference from the rest of the registry (pp, Newcombe 95% CI)",
        "industry": "Industry", "academic_label": "Academic",
        "why_word": "word", "why_species": "same species",
        "fig_mean_year": "Mean start year", "dim": "Dimension",
    },
    "es": {
        "pp": "p.p.", "to": "a", "and": "y", "ci": "IC 95%", "title": "Cienciometría de los ensayos clínicos veterinarios",
        "subtitle": "Registro AVMA de ensayos clínicos veterinarios — tema: {topic}",
        "generated": "Generado el {date} por el plugin veterinary-clinical-trials {version}; snapshot del registro del "
                     "{snapshot} ({n} estudios); resultados {sha}.",
        "toc": "Índice", "figure": "Figura", "table": "Tabla", "supp": "Tabla suplementaria",
        "data_table": "Datos de la figura",
        "s_summary": "Resumen", "s_selection": "Selección de los estudios", "s_production": "Producción en el tiempo",
        "s_profile": "Perfil de los estudios", "s_comparisons": "Comparación con el resto del registro",
        "s_funding": "Financiación", "s_institutions": "Instituciones y geografía", "s_investigators": "Investigadores",
        "s_design": "Diseño de los estudios", "s_transparency": "Transparencia", "s_networks": "Redes",
        "s_thematic": "Estructura temática", "s_warnings": "Avisos y limitaciones", "s_methods": "Métodos y parámetros",
        "s_references": "Referencias metodológicas", "s_annex": "Anexo: estudios incluidos",
        "s_supp": "Material suplementario", "s_related": "Estudios más cercanos en el registro",
        "col_label": "Categoría", "col_topic": "Tema", "col_baseline": "Resto del registro",
        "col_diff": "Diferencia (IC 95%)", "col_n": "n", "col_studies": "Estudios", "col_share": "% de los estudios",
        "col_name": "Nombre", "col_type": "Tipo", "col_state": "Estado", "col_year": "Año", "col_code": "Código",
        "col_title": "Título", "col_status": "Situación", "col_species": "Especie", "col_inst": "Institución responsable",
        "col_cluster": "Clúster", "col_size": "Ítems", "col_top": "Ítems principales", "col_mean_year": "Año medio",
        "col_industry": "% industria", "col_theme": "Tema", "col_quadrant": "Cuadrante",
        "col_centrality": "Centralidad", "col_density": "Densidad", "col_term": "Término",
        "col_q": "Año (Q1–mediana–Q3)", "col_param": "Parámetro", "col_value": "Valor", "col_p": "p", "col_q_bh": "q (BH)",
        "col_analysis": "Análisis", "col_why": "Proximidad", "col_period": "Período", "col_ci": "IC 95%",
        "col_count": "Conteo", "col_funder": "Financiador", "col_n_items": "n",
        "motor": "motor", "niche": "nicho", "basic": "básico", "emerging_or_declining": "emergente o en declive",
        "collaboration": "colaboración entre instituciones", "funder_institution": "financiador × institución",
        "terms": "coocurrencia de términos", "network": "Red", "other_clusters": "otros clústeres",
        "incomplete": "año incompleto", "registry_share": "% del registro", "studies_per_year": "Estudios por año de inicio",
        "funder_kind": "financiador", "institution_kind": "institución",
        "fig_forest": "Diferencia respecto al resto del registro (p.p., IC 95% de Newcombe)",
        "industry": "Industria", "academic_label": "Académica",
        "why_word": "palabra", "why_species": "misma especie",
        "fig_mean_year": "Año medio de inicio", "dim": "Dimensión",
    },
}

# --------------------------------------------------------------------------- sentence templates
TEXT: dict[str, dict[str, str]] = {
    "pt": {
        "n_found": "Foram incluídos {n} estudos sobre {topic}, {share} dos {N} estudos do registro AVMA no snapshot "
                   "de {snapshot}, com início entre {y0} e {y1}.",
        "species": "Espécies estudadas: {list}.",
        "trend": "Entre {a} e {b}, o número anual de estudos {phrase} (inclinação de Sen {slope} estudos/ano; IC 95% "
                 "{ci}).",
        "trend_up": "aumentou", "trend_down": "diminuiu", "trend_none": "não mostrou tendência monotônica",
        "trend_insufficient": "Anos completos insuficientes para estimar tendência.",
        "recruiting": "{k} estudos estavam recrutando na data do snapshot.",
        "duration": "A duração planejada mediana foi de {m} dias (IIQ {q1}–{q3}), contra {bm} dias no restante do "
                    "registro (deslocamento de Hodges–Lehmann {hl} dias; IC 95% {ci}).",
        "cmp": "{what}: {tp} no tema contra {bp} no restante do registro (diferença {diff}; IC 95% {ci}).",
        "cmp_note": "Diferenças entre proporções em pontos percentuais, com IC 95% de Newcombe, sem ajuste para "
                    "comparações múltiplas; os valores p e q (Benjamini–Hochberg) estão na Tabela suplementar S1.",
        "funding_text": "{k} estudos ({pct}) descrevem as fontes de financiamento em texto livre.",
        "top_funders": "Financiadores mais citados: {list}.",
        "industry_period": "Proporção de estudos com financiamento da indústria por período: {list}.",
        "lead_top": "A instituição responsável mais frequente foi {name} ({k} estudos; {pct}).",
        "concentration": "Concentração entre {e} instituições responsáveis: Gini {g}, HHI {h}; as cinco maiores "
                         "respondem por {top5} dos estudos (restante do registro: Gini {bg}).",
        "states": "Estados/províncias com mais estudos: {list}.",
        "inv": "{d} investigadores distintos; mediana de {m} investigador(es) por estudo.",
        "lotka": "Distribuição de produtividade com expoente de Lotka {e} (KS {ks}).",
        "lotka_none": "O expoente de Lotka não foi estimado (menos de 30 investigadores ou de 3 níveis de produtividade).",
        "inv_note": "A identidade do investigador é o nome como escrito no registro (sem ORCID); homônimos e variantes "
                    "não são resolvidos.",
        "design_note": "No registro, randomização e cegamento não marcados podem significar 'não informado'.",
        "random_period": "Proporção de estudos randomizados por período: {list}.",
        "outcomes": "Mediana de {p} desfecho(s) primário(s) e {s} secundário(s) por estudo.",
        "net": "A rede de {name} tem {n} itens e {e} ligações no maior componente conectado ({share} dos estudos com "
               "itens), agrupados em {k} clusters (resolução {r}; ARI médio entre sementes {ari}).",
        "net_clusters": "Maiores clusters: {list}.",
        "net_left_out": "{k} estudo(s) com mais de {m} instituições ficaram fora da rede de colaboração.",
        "net_unstable": "Os clusters desta rede são instáveis entre execuções; interprete os agrupamentos com cautela.",
        "excluded_terms": "Termos de busca e de espécie excluídos da rede de termos: {list}.",
        "tmap": "Temas por quadrante do mapa temático: {list}.",
        "tbp": "Proporção dos estudos de cada período que contêm termos de cada tema (Figura {fig}).",
        "trend_topics": "Termos com ano mediano de início mais recente: {list}.",
        "mca": "Análise de correspondência múltipla com {t} termos em {s} estudos: as duas primeiras dimensões "
               "explicam {raw} da inércia ({bz} com a correção de Benzécri); k-means com k = {k} (silhueta {sil}).",
        "three_field": "Fluxos entre os principais itens de {fields}, contados em estudos (Figura {fig}).",
        "empty": "Nenhum estudo do registro AVMA corresponde ao tema \"{topic}\" no snapshot de {snapshot}. O "
                 "registro tem {N} estudos, sobretudo em cães e gatos; abaixo, os estudos mais próximos (mesma "
                 "espécie, área ou intervenção) e os termos sugeridos para rever a especificação.",
        "pending_only": "Nenhum estudo foi incluído automaticamente; {k} estudo(s) aguardam a triagem por critérios "
                        "antes de qualquer análise.",
        "suggested": "Termos que aparecem nos candidatos e podem refinar a busca: {list}.",
        "flow": "Candidatos: {inc} incluídos pela regra, {rev} para revisão e {exc} excluídos; após a triagem, {final} "
                "estudos incluídos ({pending} sem decisão, fora da análise).",
        "screening": "Triagem por critérios: {by_source}.",
        "terms_spec": "Termos de busca: {terms}. Espécies: {species}. Campos: {fields}.",
        "omitted": "{what} não calculada: {reason}",
        "methods": [
            ("Fonte: registro AVMA de ensaios clínicos veterinários (veterinaryclinicaltrials.org), coletado por completo "
            "no snapshot de {snapshot} ({N} estudos); o registro é a única fonte de ensaios."),
            ("Seleção: regra auditável sobre o snapshot (frases exatas, sinônimos e categorias do registro, com "
            "exclusão de menções negadas), seguida de triagem de todos os candidatos por critérios explícitos de "
            "inclusão e exclusão (agente e revisão humana, com precedência humano > agente > regra)."),
            ("Normalização: instituição responsável pelo domínio institucional do contato, centros participantes, "
            "financiadores por dicionário curado, classes de desfecho por regras e termos por tesauro "
            "(versão {norm})."),
            ("Estatística: o registro é um censo; cada comparação com o restante do registro é apresentada como tamanho "
            "de efeito com IC 95% (diferença de proporções em pontos percentuais pelo método híbrido de Newcombe; "
            "deslocamento de Hodges–Lehmann; inclinação de Sen com IC de Gilbert), lida sob a visão de "
            "superpopulação. Proporções isoladas com IC de Wilson. Testes exatos de Fisher, Mann–Whitney e "
            "Mann–Kendall, com ajuste de Benjamini–Hochberg por tabela, estão no material suplementar. O ano do "
            "snapshot, incompleto, fica fora das tendências e dos períodos."),
            ("Redes: contagem completa (fracionária para colaboração), normalização por association strength, layout "
            "VOS (atração 2, repulsão 1), agrupamento Leiden com a função de qualidade do VOSviewer (resolução {res}), "
            "sensibilidade por grade de resoluções e por sementes (ARI), seguindo van Eck & Waltman. Redes exigem "
            "pelo menos {min_studies} estudos."),
            ("Estrutura temática: mapa temático pela centralidade e densidade de Callon sobre o índice de "
            "equivalência; evolução por períodos; trend topics; análise de correspondência múltipla com k-means; "
            "diagramas de três campos."),
            ("Todo número deste relatório foi calculado pelo plugin veterinary-clinical-trials {version} "
            "(análise {aversion}); o texto é montado por modelos a partir dos resultados ({sha})."),
        ],
    },
    "en": {
        "n_found": "{n} studies on {topic} were included, {share} of the {N} studies in the AVMA registry snapshot of "
                   "{snapshot}, starting between {y0} and {y1}.",
        "species": "Species studied: {list}.",
        "trend": "From {a} to {b}, the annual number of studies {phrase} (Sen slope {slope} studies/year; 95% CI {ci}).",
        "trend_up": "increased", "trend_down": "decreased", "trend_none": "showed no monotonic trend",
        "trend_insufficient": "Too few complete years to estimate a trend.",
        "recruiting": "{k} studies were recruiting on the snapshot date.",
        "duration": "The median planned duration was {m} days (IQR {q1}–{q3}), against {bm} days in the rest of the "
                    "registry (Hodges–Lehmann shift {hl} days; 95% CI {ci}).",
        "cmp": "{what}: {tp} in the topic against {bp} in the rest of the registry (difference {diff}; 95% CI {ci}).",
        "cmp_note": "Differences between proportions in percentage points, with Newcombe 95% CIs not adjusted for "
                    "multiple comparisons; p and q values (Benjamini–Hochberg) are in Supplementary Table S1.",
        "funding_text": "{k} studies ({pct}) describe their funding sources in free text.",
        "top_funders": "Most cited funders: {list}.",
        "industry_period": "Share of studies with industry funding by period: {list}.",
        "lead_top": "The most frequent lead institution was {name} ({k} studies; {pct}).",
        "concentration": "Concentration among {e} lead institutions: Gini {g}, HHI {h}; the top five account for "
                         "{top5} of the studies (rest of registry: Gini {bg}).",
        "states": "States/provinces with most studies: {list}.",
        "inv": "{d} distinct investigators; median of {m} investigator(s) per study.",
        "lotka": "Productivity distribution with Lotka exponent {e} (KS {ks}).",
        "lotka_none": "The Lotka exponent was not estimated (fewer than 30 investigators or 3 productivity levels).",
        "inv_note": "Investigator identity is the name as written in the registry (no ORCID); homonyms and variants "
                    "are not resolved.",
        "design_note": "In the registry, randomization and blinding left unmarked may mean 'not reported'.",
        "random_period": "Share of randomized studies by period: {list}.",
        "outcomes": "Median of {p} primary and {s} secondary outcome(s) per study.",
        "net": "The {name} network has {n} items and {e} links in its largest connected component ({share} of the "
               "studies with items), grouped in {k} clusters (resolution {r}; mean ARI across seeds {ari}).",
        "net_clusters": "Largest clusters: {list}.",
        "net_left_out": "{k} study(ies) with more than {m} institutions were left out of the collaboration network.",
        "net_unstable": "The clusters of this network are unstable across runs; interpret the groupings with care.",
        "excluded_terms": "Search and species terms excluded from the term network: {list}.",
        "tmap": "Themes by quadrant of the thematic map: {list}.",
        "tbp": "Share of each period's studies that contain terms of each theme (Figure {fig}).",
        "trend_topics": "Terms with the most recent median start year: {list}.",
        "mca": "Multiple correspondence analysis with {t} terms in {s} studies: the first two dimensions explain {raw} "
               "of the inertia ({bz} with Benzécri's correction); k-means with k = {k} (silhouette {sil}).",
        "three_field": "Flows between the main items of {fields}, counted in studies (Figure {fig}).",
        "empty": "No study in the AVMA registry matches the topic \"{topic}\" in the snapshot of {snapshot}. The "
                 "registry has {N} studies, mostly in dogs and cats; below are the closest studies (same species, "
                 "field or intervention) and the suggested terms to revise the specification.",
        "pending_only": "No study was included automatically; {k} study(ies) await criteria-based screening before any "
                        "analysis.",
        "suggested": "Terms found among the candidates that may refine the search: {list}.",
        "flow": "Candidates: {inc} included by the rule, {rev} for review and {exc} excluded; after screening, {final} "
                "studies included ({pending} undecided, left out of the analysis).",
        "screening": "Criteria-based screening: {by_source}.",
        "terms_spec": "Search terms: {terms}. Species: {species}. Fields: {fields}.",
        "omitted": "{what} not computed: {reason}",
        "methods": [
            ("Source: AVMA Veterinary Clinical Trials Registry (veterinaryclinicaltrials.org), fully harvested in the "
            "snapshot of {snapshot} ({N} studies); the registry is the only source of trials."),
            ("Selection: an auditable rule on the snapshot (exact phrases, synonyms and registry categories, excluding "
            "negated mentions), followed by screening of every candidate against explicit inclusion and exclusion "
            "criteria (agent and human review; precedence human > agent > rule)."),
            ("Normalization: lead institution from the institutional domain of the contact, participating sites, "
            "funders by a curated dictionary, outcome classes by rules and terms by a thesaurus (version {norm})."),
            ("Statistics: the registry is a census; each comparison with the rest of the registry is reported as an "
            "effect size with a 95% CI (difference in proportions in percentage points by Newcombe's hybrid score "
            "method; Hodges–Lehmann shift; Sen slope with Gilbert's CI), read under a superpopulation view. Single "
            "proportions carry Wilson CIs. Fisher exact, Mann–Whitney and Mann–Kendall tests, with Benjamini–Hochberg "
            "adjustment within tables, are in the supplementary material. The incomplete snapshot year is left out "
            "of trends and periods."),
            ("Networks: full counting (fractional for collaboration), association-strength normalization, VOS layout "
            "(attraction 2, repulsion 1), Leiden clustering with the VOSviewer quality function (resolution {res}), "
            "sensitivity across a resolution grid and seeds (ARI), following van Eck & Waltman. Networks require at "
            "least {min_studies} studies."),
            ("Thematic structure: thematic map by Callon centrality and density on the equivalence index; evolution "
            "by period; trend topics; multiple correspondence analysis with k-means; three-field plots."),
            ("Every number in this report was computed by the veterinary-clinical-trials plugin {version} (analysis "
            "{aversion}); the text is assembled from templates filled with the results ({sha})."),
        ],
    },
    "es": {
        "n_found": "Se incluyeron {n} estudios sobre {topic}, {share} de los {N} estudios del registro AVMA en el "
                   "snapshot del {snapshot}, con inicio entre {y0} y {y1}.",
        "species": "Especies estudiadas: {list}.",
        "trend": "Entre {a} y {b}, el número anual de estudios {phrase} (pendiente de Sen {slope} estudios/año; IC 95% "
                 "{ci}).",
        "trend_up": "aumentó", "trend_down": "disminuyó", "trend_none": "no mostró tendencia monótona",
        "trend_insufficient": "Años completos insuficientes para estimar la tendencia.",
        "recruiting": "{k} estudios estaban reclutando en la fecha del snapshot.",
        "duration": "La duración planificada mediana fue de {m} días (RIC {q1}–{q3}), frente a {bm} días en el resto "
                    "del registro (desplazamiento de Hodges–Lehmann {hl} días; IC 95% {ci}).",
        "cmp": "{what}: {tp} en el tema frente a {bp} en el resto del registro (diferencia {diff}; IC 95% {ci}).",
        "cmp_note": "Diferencias entre proporciones en puntos porcentuales, con IC 95% de Newcombe sin ajuste por "
                    "comparaciones múltiples; los valores p y q (Benjamini–Hochberg) están en la Tabla suplementaria S1.",
        "funding_text": "{k} estudios ({pct}) describen sus fuentes de financiación en texto libre.",
        "top_funders": "Financiadores más citados: {list}.",
        "industry_period": "Proporción de estudios con financiación de la industria por período: {list}.",
        "lead_top": "La institución responsable más frecuente fue {name} ({k} estudios; {pct}).",
        "concentration": "Concentración entre {e} instituciones responsables: Gini {g}, HHI {h}; las cinco mayores "
                         "reúnen el {top5} de los estudios (resto del registro: Gini {bg}).",
        "states": "Estados/provincias con más estudios: {list}.",
        "inv": "{d} investigadores distintos; mediana de {m} investigador(es) por estudio.",
        "lotka": "Distribución de productividad con exponente de Lotka {e} (KS {ks}).",
        "lotka_none": "No se estimó el exponente de Lotka (menos de 30 investigadores o de 3 niveles de productividad).",
        "inv_note": "La identidad del investigador es el nombre tal como figura en el registro (sin ORCID); no se "
                    "resuelven homónimos ni variantes.",
        "design_note": "En el registro, la aleatorización y el enmascaramiento no marcados pueden significar 'no "
                       "informado'.",
        "random_period": "Proporción de estudios aleatorizados por período: {list}.",
        "outcomes": "Mediana de {p} desenlace(s) primario(s) y {s} secundario(s) por estudio.",
        "net": "La red de {name} tiene {n} ítems y {e} enlaces en su mayor componente conexo ({share} de los estudios "
               "con ítems), agrupados en {k} clústeres (resolución {r}; ARI medio entre semillas {ari}).",
        "net_clusters": "Mayores clústeres: {list}.",
        "net_left_out": "{k} estudio(s) con más de {m} instituciones quedaron fuera de la red de colaboración.",
        "net_unstable": "Los clústeres de esta red son inestables entre ejecuciones; interprete los agrupamientos con "
                        "cautela.",
        "excluded_terms": "Términos de búsqueda y de especie excluidos de la red de términos: {list}.",
        "tmap": "Temas por cuadrante del mapa temático: {list}.",
        "tbp": "Proporción de los estudios de cada período que contienen términos de cada tema (Figura {fig}).",
        "trend_topics": "Términos con el año mediano de inicio más reciente: {list}.",
        "mca": "Análisis de correspondencias múltiples con {t} términos en {s} estudios: las dos primeras dimensiones "
               "explican el {raw} de la inercia ({bz} con la corrección de Benzécri); k-means con k = {k} (silueta {sil}).",
        "three_field": "Flujos entre los principales ítems de {fields}, contados en estudios (Figura {fig}).",
        "empty": "Ningún estudio del registro AVMA corresponde al tema \"{topic}\" en el snapshot del {snapshot}. El "
                 "registro tiene {N} estudios, sobre todo en perros y gatos; abajo, los estudios más cercanos (misma "
                 "especie, área o intervención) y los términos sugeridos para revisar la especificación.",
        "pending_only": "Ningún estudio se incluyó automáticamente; {k} estudio(s) esperan el cribado por criterios "
                        "antes de cualquier análisis.",
        "suggested": "Términos presentes en los candidatos que pueden afinar la búsqueda: {list}.",
        "flow": "Candidatos: {inc} incluidos por la regla, {rev} para revisión y {exc} excluidos; tras el cribado, "
                "{final} estudios incluidos ({pending} sin decisión, fuera del análisis).",
        "screening": "Cribado por criterios: {by_source}.",
        "terms_spec": "Términos de búsqueda: {terms}. Especies: {species}. Campos: {fields}.",
        "omitted": "{what} no calculada: {reason}",
        "methods": [
            ("Fuente: registro AVMA de ensayos clínicos veterinarios (veterinaryclinicaltrials.org), recolectado por "
            "completo en el snapshot del {snapshot} ({N} estudios); el registro es la única fuente de ensayos."),
            ("Selección: regla auditable sobre el snapshot (frases exactas, sinónimos y categorías del registro, "
            "excluyendo menciones negadas), seguida del cribado de todos los candidatos con criterios explícitos de "
            "inclusión y exclusión (agente y revisión humana; precedencia humano > agente > regla)."),
            ("Normalización: institución responsable por el dominio institucional del contacto, centros participantes, "
            "financiadores por diccionario curado, clases de desenlace por reglas y términos por tesauro "
            "(versión {norm})."),
            ("Estadística: el registro es un censo; cada comparación con el resto del registro se presenta como tamaño "
            "del efecto con IC 95% (diferencia de proporciones en puntos porcentuales por el método híbrido de "
            "Newcombe; desplazamiento de Hodges–Lehmann; pendiente de Sen con IC de Gilbert), leída bajo la visión de "
            "superpoblación. Proporciones aisladas con IC de Wilson. Las pruebas exactas de Fisher, Mann–Whitney y "
            "Mann–Kendall, con ajuste de Benjamini–Hochberg por tabla, están en el material suplementario. El año "
            "del snapshot, incompleto, queda fuera de las tendencias y los períodos."),
            ("Redes: conteo completo (fraccionado para colaboración), normalización por association strength, layout "
            "VOS (atracción 2, repulsión 1), agrupamiento Leiden con la función de calidad de VOSviewer (resolución "
            "{res}), sensibilidad por rejilla de resoluciones y semillas (ARI), siguiendo a van Eck y Waltman. Las "
            "redes exigen al menos {min_studies} estudios."),
            ("Estructura temática: mapa temático por centralidad y densidad de Callon sobre el índice de equivalencia; "
            "evolución por períodos; trend topics; análisis de correspondencias múltiples con k-means; diagramas de "
            "tres campos."),
            ("Todos los números de este informe fueron calculados por el plugin veterinary-clinical-trials {version} "
            "(análisis {aversion}); el texto se arma con plantillas a partir de los resultados ({sha})."),
        ],
    },
}

# reasons for omitted analyses and warnings, by code
OMIT: dict[str, dict[str, str]] = {
    "pt": {
        "too_few_studies": "{n} estudos (mínimo {min}).",
        "small_network": "maior componente com {nodes} itens e {edges} ligações (mínimo {min_nodes} e {min_edges}).",
        "few_themes": "{themes} tema(s) (mínimo {min}).",
        "few_periods": "menos de 2 períodos com estudos suficientes.",
        "few_median_years": "menos de 3 anos medianos distintos entre os termos frequentes.",
        "few_terms": "{terms} termos frequentes em {studies} estudos (mínimo {min_terms} termos e {min_studies} estudos).",
        "extra_missing": "dependências do extra [sciento] ausentes ({module}).",
    },
    "en": {
        "too_few_studies": "{n} studies (minimum {min}).",
        "small_network": "largest component with {nodes} items and {edges} links (minimum {min_nodes} and {min_edges}).",
        "few_themes": "{themes} theme(s) (minimum {min}).",
        "few_periods": "fewer than 2 periods with enough studies.",
        "few_median_years": "fewer than 3 distinct median years among frequent terms.",
        "few_terms": "{terms} frequent terms in {studies} studies (minimum {min_terms} terms and {min_studies} studies).",
        "extra_missing": "missing dependencies of the [sciento] extra ({module}).",
    },
    "es": {
        "too_few_studies": "{n} estudios (mínimo {min}).",
        "small_network": "mayor componente con {nodes} ítems y {edges} enlaces (mínimo {min_nodes} y {min_edges}).",
        "few_themes": "{themes} tema(s) (mínimo {min}).",
        "few_periods": "menos de 2 períodos con estudios suficientes.",
        "few_median_years": "menos de 3 años medianos distintos entre los términos frecuentes.",
        "few_terms": "{terms} términos frecuentes en {studies} estudios (mínimo {min_terms} términos y {min_studies} "
                     "estudios).",
        "extra_missing": "faltan dependencias del extra [sciento] ({module}).",
    },
}

WARN: dict[str, dict[str, str]] = {
    "pt": {
        "pending_review": "{n} estudos ainda sem decisão na triagem ficaram fora da análise.",
        "tiny_topic": "Só {n} estudos: o relatório é um perfil descritivo; as comparações têm pouca informação.",
        "small_topic": "{n} estudos: as proporções têm intervalos largos e as análises por período são limitadas.",
        "coverage": "Campo {field} preenchido em {k} de {n} estudos.",
        "legacy": "{k} de {n} estudos vêm da migração do antigo AVMA Animal Health Studies Database (VCT16…); o ano de "
                  "registro deles não é o ano real de cadastro.",
        "not_reported": "Randomização e cegamento não marcados podem significar 'não informado'; grupo controle e tipo "
                        "de estudo estão vazios no registro e não foram analisados.",
        "incomplete_year": "{year} está incompleto no snapshot e ficou fora das tendências.",
        "single_period": "Estudos insuficientes para comparar períodos.",
        "networks_omitted": "Redes e análises temáticas omitidas: {n} estudos (mínimo {min}).",
        "network_omitted": "Rede de {network} omitida.",
        "network_unstable": "Clusters da rede de {network} instáveis (ARI médio {ari}).",
        "analysis_omitted": "{analysis} omitida.",
        "evolution_period_maps_omitted": "Mapas temáticos por período inviáveis (poucas palavras-chave por estudo); a "
                                         "evolução mostra a proporção dos temas globais por período.",
        "sciento_extra_missing": "Extra [sciento] ausente: redes e estrutura temática não calculadas.",
        "needs_review": "Estudos que citam o tema só em campos fracos precisam de triagem.",
        "empty_topic": "Nenhum estudo do registro corresponde ao tema.",
        "registry_scope": "O registro AVMA é voluntário, norte-americano e voltado a pequenos animais: este relatório "
                          "descreve os ensaios registrados nele, não toda a pesquisa clínica veterinária do tema.",
        "network_params": "Os clusters dependem dos parâmetros das redes; os parâmetros e a sensibilidade estão em "
                          "Métodos.",
    },
    "en": {
        "pending_review": "{n} studies still undecided in the screening were left out of the analysis.",
        "tiny_topic": "Only {n} studies: the report is a descriptive profile; comparisons carry little information.",
        "small_topic": "{n} studies: proportions have wide intervals and period analyses are limited.",
        "coverage": "Field {field} filled in {k} of {n} studies.",
        "legacy": "{k} of {n} studies come from the migration of the former AVMA Animal Health Studies Database "
                  "(VCT16…); their registration year is not the real registration year.",
        "not_reported": "Randomization and blinding left unmarked may mean 'not reported'; control group and study type "
                        "are empty in the registry and were not analyzed.",
        "incomplete_year": "{year} is incomplete in the snapshot and was left out of trends.",
        "single_period": "Too few studies to compare periods.",
        "networks_omitted": "Networks and thematic analyses omitted: {n} studies (minimum {min}).",
        "network_omitted": "The {network} network was omitted.",
        "network_unstable": "Unstable clusters in the {network} network (mean ARI {ari}).",
        "analysis_omitted": "{analysis} omitted.",
        "evolution_period_maps_omitted": "Per-period thematic maps are not viable (few keywords per study); the "
                                         "evolution shows the share of the global themes by period.",
        "sciento_extra_missing": "Missing [sciento] extra: networks and thematic structure not computed.",
        "needs_review": "Studies that mention the topic only in weak fields need screening.",
        "empty_topic": "No study in the registry matches the topic.",
        "registry_scope": "The AVMA registry is voluntary, North American and focused on small animals: this report "
                          "describes the trials registered there, not all veterinary clinical research on the topic.",
        "network_params": "Clusters depend on the network parameters; parameters and sensitivity are in Methods.",
    },
    "es": {
        "pending_review": "{n} estudios aún sin decisión en el cribado quedaron fuera del análisis.",
        "tiny_topic": "Solo {n} estudios: el informe es un perfil descriptivo; las comparaciones aportan poca "
                      "información.",
        "small_topic": "{n} estudios: las proporciones tienen intervalos amplios y los análisis por período son "
                       "limitados.",
        "coverage": "Campo {field} completado en {k} de {n} estudios.",
        "legacy": "{k} de {n} estudios provienen de la migración de la antigua AVMA Animal Health Studies Database "
                  "(VCT16…); su año de registro no es el año real de alta.",
        "not_reported": "La aleatorización y el enmascaramiento no marcados pueden significar 'no informado'; grupo "
                        "control y tipo de estudio están vacíos en el registro y no se analizaron.",
        "incomplete_year": "{year} está incompleto en el snapshot y quedó fuera de las tendencias.",
        "single_period": "Estudios insuficientes para comparar períodos.",
        "networks_omitted": "Redes y análisis temáticos omitidos: {n} estudios (mínimo {min}).",
        "network_omitted": "Red de {network} omitida.",
        "network_unstable": "Clústeres inestables en la red de {network} (ARI medio {ari}).",
        "analysis_omitted": "{analysis} omitido.",
        "evolution_period_maps_omitted": "Mapas temáticos por período inviables (pocas palabras clave por estudio); la "
                                         "evolución muestra la proporción de los temas globales por período.",
        "sciento_extra_missing": "Falta el extra [sciento]: redes y estructura temática no calculadas.",
        "needs_review": "Los estudios que citan el tema solo en campos débiles necesitan cribado.",
        "empty_topic": "Ningún estudio del registro corresponde al tema.",
        "registry_scope": "El registro AVMA es voluntario, norteamericano y centrado en pequeños animales: este informe "
                          "describe los ensayos registrados en él, no toda la investigación clínica veterinaria del tema.",
        "network_params": "Los clústeres dependen de los parámetros de las redes; parámetros y sensibilidad en Métodos.",
    },
}

ANALYSIS_NAMES: dict[str, dict[str, str]] = {
    "pt": {"thematic_map": "Mapa temático", "evolution": "Evolução temática", "trend_topics": "Trend topics",
           "conceptual_structure": "Estrutura conceitual", "three_field": "Diagrama de três campos"},
    "en": {"thematic_map": "Thematic map", "evolution": "Thematic evolution", "trend_topics": "Trend topics",
           "conceptual_structure": "Conceptual structure", "three_field": "Three-field plot"},
    "es": {"thematic_map": "Mapa temático", "evolution": "Evolución temática", "trend_topics": "Trend topics",
           "conceptual_structure": "Estructura conceptual", "three_field": "Diagrama de tres campos"},
}

FIELD_NAMES: dict[str, dict[str, str]] = {
    "pt": {"funding_sources": "fontes de financiamento", "keywords": "palavras-chave", "sites": "locais",
           "outcomes": "desfechos", "funder": "financiador", "lead_institution": "instituição responsável",
           "subfield": "subárea", "intervention": "intervenção", "outcome_class": "classe de desfecho",
           "species": "espécie"},
    "en": {"funding_sources": "funding sources", "keywords": "keywords", "sites": "sites", "outcomes": "outcomes",
           "funder": "funder", "lead_institution": "lead institution", "subfield": "sub-field",
           "intervention": "intervention", "outcome_class": "outcome class", "species": "species"},
    "es": {"funding_sources": "fuentes de financiación", "keywords": "palabras clave", "sites": "sitios",
           "outcomes": "desenlaces", "funder": "financiador", "lead_institution": "institución responsable",
           "subfield": "subárea", "intervention": "intervención", "outcome_class": "clase de desenlace",
           "species": "especie"},
}

COMPARISON_NAMES: dict[str, dict[str, str]] = {
    "pt": {"randomized": "Randomizados", "investigator_blinded": "Investigador cego", "owner_blinded": "Tutor cego",
           "multicenter": "Multicêntricos (2+ instituições)", "results_posted": "Resultados publicados no registro",
           "industry": "Financiamento da indústria", "corporate_network_site": "Com centro de rede corporativa"},
    "en": {"randomized": "Randomized", "investigator_blinded": "Investigator blinded", "owner_blinded": "Owner blinded",
           "multicenter": "Multicenter (2+ institutions)", "results_posted": "Results posted in the registry",
           "industry": "Industry funding", "corporate_network_site": "With a corporate-network site"},
    "es": {"randomized": "Aleatorizados", "investigator_blinded": "Investigador enmascarado",
           "owner_blinded": "Propietario enmascarado", "multicenter": "Multicéntricos (2+ instituciones)",
           "results_posted": "Resultados publicados en el registro", "industry": "Financiación de la industria",
           "corporate_network_site": "Con centro de red corporativa"},
}

PROFILE_NAMES: dict[str, dict[str, str]] = {
    "pt": {"species": "Espécie", "primaryField": "Área principal", "subfield": "Subárea",
           "interventionType": "Tipo de intervenção", "financialIncentive": "Custeio para o tutor"},
    "en": {"species": "Species", "primaryField": "Primary field", "subfield": "Sub-field",
           "interventionType": "Intervention type", "financialIncentive": "Owner cost coverage"},
    "es": {"species": "Especie", "primaryField": "Área principal", "subfield": "Subárea",
           "interventionType": "Tipo de intervención", "financialIncentive": "Cobertura de costos para el propietario"},
}

REFERENCES = [
    ("Aria M, Cuccurullo C. bibliometrix: An R-tool for comprehensive science mapping analysis. J Informetr. "
    "2017;11(4):959–975. doi:10.1016/j.joi.2017.08.007"),
    "Benjamini Y, Hochberg Y. Controlling the false discovery rate. J R Stat Soc B. 1995;57(1):289–300.",
    ("Callon M, Courtial JP, Laville F. Co-word analysis as a tool for describing the network of interactions between "
    "basic and technological research. Scientometrics. 1991;22(1):155–205."),
    ("Cobo MJ, López-Herrera AG, Herrera-Viedma E, Herrera F. An approach for detecting, quantifying, and visualizing "
    "the evolution of a research field. J Informetr. 2011;5(1):146–166."),
    "Gilbert RO. Statistical Methods for Environmental Pollution Monitoring. New York: Van Nostrand Reinhold; 1987.",
    "Hollander M, Wolfe DA. Nonparametric Statistical Methods. 2nd ed. New York: Wiley; 1999.",
    ("Newcombe RG. Interval estimation for the difference between independent proportions: comparison of eleven "
    "methods. Stat Med. 1998;17(8):873–890."),
    ("Perianes-Rodriguez A, Waltman L, van Eck NJ. Constructing bibliometric networks: a comparison between full and "
    "fractional counting. J Informetr. 2016;10(4):1178–1195."),
    "Sen PK. Estimates of the regression coefficient based on Kendall's tau. J Am Stat Assoc. 1968;63:1379–1389.",
    ("Traag VA, Waltman L, van Eck NJ. From Louvain to Leiden: guaranteeing well-connected communities. Sci Rep. "
    "2019;9:5233."),
    "van Eck NJ, Waltman L. How to normalize cooccurrence data? J Am Soc Inf Sci Technol. 2009;60(8):1635–1651.",
    ("van Eck NJ, Waltman L, Dekker R, van den Berg J. A comparison of two techniques for bibliometric mapping: "
    "multidimensional scaling and VOS. J Am Soc Inf Sci Technol. 2010;61(12):2405–2416."),
    ("Waltman L, van Eck NJ, Noyons ECM. A unified approach to mapping and clustering of bibliometric networks. "
    "J Informetr. 2010;4(4):629–635."),
    ("Wilson EB. Probable inference, the law of succession, and statistical inference. J Am Stat Assoc. "
    "1927;22:209–212."),
]


def t(lang: str, key: str, **kw: Any) -> str:
    return TEXT[lang][key].format(**kw)


def ui(lang: str, key: str, **kw: Any) -> str:
    s = UI[lang][key]
    return s.format(**kw) if kw else s
