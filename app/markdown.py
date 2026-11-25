"""Markdown formatting for answers and explanations."""


def answer_md(answer: dict) -> str:
    """Format an answer to Markdown."""
    lines = []

    def tag(n) -> str:
        return f" [{n}]" if n else ""

    if answer.get("answer"):
        lines.append(answer["answer"] + tag(answer.get("answer_source")))
        if answer.get("note"):
            lines.append(f"_{answer['note']}_")
        lines.append("")

    if answer.get("steps"):
        lines.append("## Steps" + tag(answer.get("step_source")))
        for i, step in enumerate(answer["steps"], 1):
            lines.append(f"{i}. {step}")
        lines.append("")

    if answer.get("facts"):
        lines.append("## Facts")
        cites = answer.get("fact_sources", [])
        for i, fact in enumerate(answer["facts"]):
            lines.append(f"- {fact}{tag(cites[i] if i < len(cites) else None)}")
        lines.append("")

    if answer.get("sources"):
        lines.append("## Sources")
        for n, source in enumerate(answer["sources"], 1):
            title = source.get("title", "Page")
            url = source.get("url", "#")
            updated = source.get("updated", "")
            lines.append(f"{n}. [{title}]({url}) — {updated}")

    return "\n".join(lines)


def explanation_md(explanation: dict) -> str:
    """Format a document explanation to Markdown."""
    lines = []

    if explanation.get("one_liner"):
        lines.append(explanation["one_liner"])
        lines.append("")

    if explanation.get("stats"):
        stats = explanation["stats"]
        lines.append("### Stats")
        for key, value in stats.items():
            lines.append(f"- **{key}**: {value}")
        lines.append("")

    if explanation.get("summary"):
        lines.append("### Summary")
        lines.append(explanation["summary"])
        lines.append("")

    if explanation.get("key_numbers"):
        lines.append("### Key Numbers")
        for num in explanation["key_numbers"]:
            lines.append(f"- {num}")
        lines.append("")

    if explanation.get("sections"):
        lines.append("### Sections")
        for section in explanation["sections"]:
            lines.append(f"- {section}")
        lines.append("")

    if explanation.get("key_points"):
        lines.append("### Key Points")
        for point in explanation["key_points"][:5]:
            if point.strip():
                lines.append(f"- {point.strip()}")
        lines.append("")

    if explanation.get("actions"):
        lines.append("### What You Need to Do")
        for action in explanation["actions"]:
            lines.append(f"- {action}")
        lines.append("")

    if explanation.get("warnings"):
        lines.append("### Watch Out For")
        for warning in explanation["warnings"]:
            lines.append(f"- {warning}")

    return "\n".join(lines)
