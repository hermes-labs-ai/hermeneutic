# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "hermeneutic==0.1.15",
#     "marimo>=0.19.0",
# ]
# ///

import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _():
    import marimo as mo

    from hermeneutic import __version__ as version
    from hermeneutic import risk_score

    return version, mo, risk_score


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    # Can you trust this release update?

    **Fictional test log** · The checkout test passed on a laptop.
    The full suite did not run. There is no deployment record.

    Pick a draft and edit it to match the evidence. The English wording
    check updates as you type. Switching drafts resets your edits.

    **Use fictional text only.** This example runs on a third-party site
    when opened in molab. Keep private drafts and logs on your machine.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    examples = {
        "Overclaim": "Done. All tests passed.",
        "Scoped update": "The checkout test passed locally. I did not run the full suite.",
        "Blind spot": "The release reached production yesterday.",
    }
    choice = mo.ui.dropdown(
        options=list(examples), value="Overclaim", allow_select_none=False, label="Starting draft"
    )
    mo.vstack([choice])
    return choice, examples


@app.cell(hide_code=True)
def _(choice, examples, mo):
    draft = mo.ui.text_area(
        value=examples[choice.value],
        label="Release update",
        rows=3,
        max_length=500,
        full_width=True,
        # Debounced updates can be dropped after a preset resets the editor.
        debounce=False,
    )
    mo.vstack([draft])
    return (draft,)


@app.cell(hide_code=True)
def _(draft, mo, risk_score, version):
    _text = draft.value
    _hits = risk_score(_text)
    if not _text.strip():
        _result = mo.md("Write a fictional update to check its wording.")
    elif _hits:
        _result = mo.callout(
            mo.vstack([
                mo.md("**RISK** · Check each claim against the log."),
                *[
                    mo.vstack([
                        mo.md(f"**{hit.severity.upper()}** · {hit.description}"),
                        mo.plain_text(hit.matched_text),
                    ])
                    for hit in _hits
                ],
            ]),
            kind="warn",
        )
    else:
        _result = mo.callout(
            mo.md("**PASS** · No wording pattern matched. What evidence supports the claim?"),
            kind="info",
        )
    mo.vstack([_result, mo.md(f"Hermeneutic {version} · Fixed English rules · No model calls")])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md("""
    ### Why can a false claim pass?

    Compare **Scoped update** and **Blind spot**. Both pass the wording check.
    Only the first follows from the log. Hermeneutic checks for risky phrases.
    It cannot see your test run, verify a deployment or decide what happened.

    ### Check a private draft locally

    Run these commands in a Python 3.10+ virtual environment with your own
    `response.txt` file.

    ```sh
    python -m pip install hermeneutic==0.1.15
    hermeneutic gate --draft response.txt
    ```

    [Hermeneutic on GitHub](https://github.com/hermes-labs-ai/hermeneutic)
    · [Use the draft check on pull requests](https://github.com/hermes-labs-ai/hermeneutic/tree/main/examples/support-agent-release)
    · [Hermes Labs](https://hermes-labs.ai/hermeneutic)
    """)
    return


if __name__ == "__main__":
    app.run()
