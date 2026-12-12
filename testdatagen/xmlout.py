"""
XML output and schema validation.

Serialises the canonical JSON (ISO 20022 element names) into pain.001.001.09 or pacs.008.001.08, placing child
elements in the order the schema defines, and validates against the official XSD. Negative cases are written
as they are, so an invalid case produces an invalid message.

In the JSON, an amount is {"Ccy": "USD", "value": "100.00"}: "value" is the element text, other keys are attributes.
"""
import os
import xml.etree.ElementTree as ET
import xmlschema
from .core import ROOT

SCHEMA_FILES = {"pain.001": "pain.001.001.09.xsd", "pacs.008": "pacs.008.001.08.xsd", "head.001": "head.001.001.02.xsd"}
ROOT_ELEMENT = {"head.001": "AppHdr"}
_schemas = {}
def schema(kind):
    if kind not in _schemas:
        _schemas[kind] = xmlschema.XMLSchema(os.path.join(ROOT, "schemas", SCHEMA_FILES[kind]))
    return _schemas[kind]

def _emit(parent, name, decl, value, ns):
    if isinstance(value, list):
        for v in value: _emit(parent, name, decl, v, ns)
        return
    el = ET.SubElement(parent, f"{{{ns}}}{name}")
    typ = decl.type if decl is not None else None
    if not isinstance(value, dict):
        el.text = "" if value is None else str(value); return
    if typ is not None and typ.is_complex() and typ.has_simple_content():
        for k, v in value.items():
            if k == "value": el.text = str(v)
            else: el.set(k, str(v))
        return
    order = {}
    if typ is not None and typ.is_complex():
        for i, e in enumerate(typ.content.iter_elements()): order.setdefault(e.local_name, (i, e))
    for k in sorted(value, key=lambda k: order.get(k, (10 ** 6, None))[0]):     # unknown elements go last
        _emit(el, k, order.get(k, (0, None))[1], value[k], ns)

def to_xml(kind, document):
    """document: the content of <Document>, e.g. {"CstmrCdtTrfInitn": {...}}. Returns XML text."""
    sch = schema(kind); ns = sch.target_namespace
    ET.register_namespace("", ns)
    name = ROOT_ELEMENT.get(kind, "Document")
    root = ET.Element(f"{{{ns}}}{name}")
    decl = sch.elements[name]; order = {e.local_name: (i, e) for i, e in enumerate(decl.type.content.iter_elements())}
    for k in sorted(document, key=lambda k: order.get(k, (10 ** 6, None))[0]):
        _emit(root, k, order.get(k, (0, None))[1], document[k], ns)
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"

def envelope(header_xml, document_xml):
    """Business message: application header and document side by side. The wrapper element follows Swift's convention; rename it for your channel."""
    strip = lambda x: x.split("?>", 1)[1].strip()
    body = "\n".join("  " + line for part in (strip(header_xml), strip(document_xml)) for line in part.splitlines())
    return '<?xml version="1.0" encoding="UTF-8"?>\n<BizMsgEnvlp>\n' + body + "\n</BizMsgEnvlp>\n"

def errors(kind, xml_text):
    """Schema validation errors as short strings; empty when the message is valid."""
    try:
        return [f"{e.path}: {e.reason}" for e in schema(kind).iter_errors(xml_text)]
    except Exception as e:      # not well-formed
        return [f"not well-formed: {e}"]

def is_valid(kind, xml_text):
    return not errors(kind, xml_text)
