import json
import textwrap

from apps.common.models import TimeStampedModel


def _pdf_escape(value):
    return str(value).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_multiline_policy_document(policy):
    schedule = policy.schedule_snapshot or {}
    conditions = policy.conditions_snapshot or []
    lines = [
        "INSURECONNECT MULTI-LINE POLICY CERTIFICATE",
        "",
        f"Policy reference: {policy.policy_number}",
        f"Provider reference: {policy.provider_reference or policy.insurer.display_name}",
        f"Insurer: {policy.insurer.display_name}",
        f"Product: {policy.product.name}",
        f"Category: {policy.category_profile.display_name}",
        f"Policyholder: {policy.customer.full_name}",
        f"Policy period: {policy.start_date:%d %b %Y} to {policy.end_date:%d %b %Y}",
        f"Premium: {policy.currency} {policy.premium:,.2f}",
    ]
    if policy.sum_insured is not None:
        lines.append(f"Sum insured: {policy.currency} {policy.sum_insured:,.2f}")
    if schedule:
        lines.extend(["", "Policy schedule:"])
        for key, value in schedule.items():
            if isinstance(value, (dict, list)):
                value = json.dumps(value, default=str, sort_keys=True)
            lines.append(f"{key}: {value}")
    if conditions:
        lines.extend(["", "Underwriting conditions:"])
        for condition in conditions:
            title = condition.get("title", "Condition")
            status = condition.get("status", "")
            lines.append(f"{title}{f' ({status})' if status else ''}")
    lines.extend(
        [
            "",
            "This certificate is issued by the insurer named above through the",
            "INSURECONNECT platform. It is valid subject to the insurer's policy",
            "terms and recorded underwriting conditions. Verify authenticity with",
            "the insurer using the policy reference shown above.",
        ]
    )

    content = ["BT", "/F1 16 Tf", "50 790 Td", "16 TL"]
    for index, line in enumerate(lines):
        wrapped = [line] if not line else textwrap.wrap(str(line), width=86) or [""]
        for part in wrapped:
            size = 16 if index == 0 else 10
            content.append(f"/F1 {size} Tf")
            content.append(f"({_pdf_escape(part)}) Tj")
            content.append("T*")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1", "replace")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
    ]

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")
    xref_at = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)
