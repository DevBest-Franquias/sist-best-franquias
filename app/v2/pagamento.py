"""Pagamento da taxa de franquia, na ficha do lead no Pipeline Closer (2.0.0-alfa.205): valor negociado, entrada, valor
restante, formas de pagamento e observações. Fica em V2Lead.data (chaves pag_*) e pode ser salvo aos poucos."""

from __future__ import annotations

from decimal import Decimal

from ..models import db
from . import crm
from .models import V2Lead
from .onboarding import _clean_unit, show_unit

ENTRADA_FORMAS = ("Pix à vista", "Boleto à vista", "Crédito à vista", "Crédito parcelado (limite)")
RESTANTE_FORMAS = ("Pix à vista", "Pix programado", "Crédito à vista", "Crédito parcelado (limite)",
                   "Crédito parcelado (recorrência)", "Boleto à vista", "Boleto parcelado (parcelas iguais)",
                   "Boleto parcelado (gradativo)")
# chave, nome, tipo (ou as opções)
FIELDS = (("pag_negociado_valor", "Valor negociado na taxa de franquia", "money"),  # 2.0.0-alfa.215
          ("pag_entrada", "Terá entrada?", ("Sim", "Não")),
          ("pag_entrada_valor", "Valor da entrada", "money"),
          ("pag_entrada_forma", "Forma de pagamento da entrada", ENTRADA_FORMAS),
          ("pag_restante_valor", "Valor restante da taxa de franquia", "money"),
          ("pag_restante_forma", "Forma de pagamento do valor restante", RESTANTE_FORMAS),
          ("pag_obs", "Observações extras", "text"))
DA_ENTRADA = ("pag_entrada_valor", "pag_entrada_forma")
MAX_OBS = 2000
ZERO = "0.00"


def _clean(kind, label: str, raw) -> str:
    if kind == "money":
        return _clean_unit("money", label, raw)
    text = str(raw or "").replace("\r\n", "\n").strip()
    if kind == "text":
        return text[:MAX_OBS]
    if text and text not in kind:
        raise crm.Refused(f"{label.rstrip('?')}: escolha uma das opções.")
    return text


def restante(value: dict) -> str:
    """2.0.0-alfa.216: o restante é o negociado menos a entrada. Sem saber da entrada (ou sem o valor dela), fica vazio; sem o
    negociado, vale o que foi digitado."""
    if not value["pag_negociado_valor"]:
        return value["pag_restante_valor"]
    if value["pag_entrada"] == "Não":
        return value["pag_negociado_valor"]
    if not value["pag_entrada_valor"]:
        return ""
    left = Decimal(value["pag_negociado_valor"]) - Decimal(value["pag_entrada_valor"])
    if left < 0:
        raise crm.Refused("A entrada não pode ser maior que o valor negociado.")
    return f"{left:.2f}"


def da_ficha(lead: V2Lead) -> dict:
    data = lead.fields()
    value = {k: data.get(k) or "" for k, _label, _kind in FIELDS}
    text = {k: show_unit("money", v) if k.endswith("_valor") else v for k, v in value.items()}
    needed = [k for k, _label, _kind in FIELDS if k != "pag_obs" and (k not in DA_ENTRADA or value["pag_entrada"] == "Sim")
              and (k != "pag_restante_forma" or value["pag_restante_valor"] != ZERO)]  # a entrada pagou tudo
    filled = any(value.values())
    done = all(value[k] for k in needed)
    return {"text": text, "filled": filled, "formas_entrada": ENTRADA_FORMAS, "formas_restante": RESTANTE_FORMAS, "max_obs": MAX_OBS,
            "calculado": bool(value["pag_negociado_valor"]), "quitado": value["pag_restante_valor"] == ZERO,
            "status": "Preenchido" if done else "Incompleto" if filled else "Pendente", "cor": "green" if done else "amber" if filled else "red"}


def save(lead: V2Lead, form, user_id: int) -> bool:
    """Salva o que veio; sem entrada, o valor e a forma dela não ficam. O registro diz o que mudou, sem os valores: ele aparece
    também para o SDR, que não vê esta seção."""
    data, changed = lead.fields(), []
    new = {k: _clean(kind, label, form.get(k)) for k, label, kind in FIELDS}
    if new["pag_entrada"] != "Sim":
        new.update(dict.fromkeys(DA_ENTRADA, ""))
    new["pag_restante_valor"] = restante(new)
    if new["pag_restante_valor"] == ZERO:
        new["pag_restante_forma"] = ""
    for key, label, _kind in FIELDS:
        if new[key] != (data.get(key) or ""):
            changed.append(label.rstrip("?"))
            data[key] = new[key]
    if changed:
        lead.set_fields(data)
        lead.updated_at = crm.now_br()
        crm._log(lead, "dados", text="Pagamento atualizado: " + ", ".join(changed), user_id=user_id)
        db.session.commit()
    return bool(changed)
