# Ask your questions from Claude

[Back to the documentation](index.md)

`wellkit-mcp` lets Claude read your workbook of well tests, clean it and calculate with Wellkit. You ask in your own words, in English or Spanish, and write no Python. It runs on your computer.

It is [experimental](status.md#experimental), and it uses the [Model Context Protocol](https://modelcontextprotocol.io), so other assistants that start local servers can use it too. It has been tried with Claude Code only.

## Before you start: what leaves your computer

The server itself opens no connection. But Claude reads its answers, so **these go to the company that runs the model**: well names, column headers, sheet and file names, some values of each column, up to 20 rows of each file, and the results for your wells. Over many questions that can add up to the whole file.

Do not use it on data that you may not share that way. The [Python library](getting-started.md) does the same calculations and sends nothing.

## Set it up

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which downloads the rest, and a folder that holds only the files you want to ask about. Its tests run on macOS, Linux and Windows. A question from Claude has been tried on macOS only, and nobody has tried files that OneDrive keeps in the cloud.

**It is not on PyPI yet.** Until the next release, write `uvx --from "git+https://github.com/teba-isea/wellkit#subdirectory=mcp" wellkit-mcp` where these steps say `uvx wellkit-mcp`.

### Claude Code

```sh
claude mcp add --scope user wellkit -- uvx wellkit-mcp --folder /path/to/field-files
```

### Claude Desktop

Open **Settings**, **Developer**, **Edit Config**, and add this to the file. Use full paths: `which uvx` prints the first one, or `where uvx` on Windows.

```json
{
  "mcpServers": {
    "wellkit": {
      "command": "/full/path/to/uvx",
      "args": ["wellkit-mcp", "--folder", "/path/to/field-files"]
    }
  }
}
```

Until the next release, `args` starts with `"--from", "git+https://github.com/teba-isea/wellkit#subdirectory=mcp"`. On Windows write each `\` of a path twice, as in `"C:\\Users\\me\\wells"`. Save the file and restart Claude Desktop.

## Ask

To try it, put the invented workbook [field.xlsx](../examples/field.xlsx) in the folder and ask:

> Which wells lost oil by 10 January 2025, and why? The tests are in field.xlsx, sheet Tests.

The workbook leaves three things unsaid. Claude may ask you first, or answer with assumptions and ask at the end. Until you have answered, treat the numbers as provisional:

- Does the gross rate include the diluent? In this workbook, yes.
- Is the water cut measured over all the liquid, diluent included? Yes.
- Where does the diluent go in? Below the pump.

With those answers Wellkit gives the same numbers as the [README](../README.md): X-03 lost 120 stb/d, X-02 lost 88 and X-01 lost 72, mostly from pump efficiency. Claude may also read the sheet Months and find that X-12 lost about 115, mostly from days without producing. X-05 gets no number: its last test contradicts itself.

| Ask about | What it needs |
| --- | --- |
| What each well makes now | Well tests |
| Which wells lost oil, and why | Well tests |
| Which tests to check first | Well tests |
| The oil of the next months | Monthly volumes |
| The diluent each well needs | Well tests, and the gravity of the crude, the diluent and the target |
| One calculation, such as a decline curve or a pump load | The numbers, with their units |

[The field questions, one by one](field-questions.md) says what each answer means.

## Check the answer

- **If it cannot read a workbook**, close it in Excel and ask again.
- **Read which wells got no number.** A well can be left out because it is stopped or its test cannot be used. [How tests and wells are judged](how-tests-are-judged.md) explains each reason.
- **Read what Claude assumed.** The server tells it to ask or to say what it assumed, but cannot force it to.
- **Check the units.** A depth in metres given as feet is calculated as feet: the server cannot tell.
- **Open the results.** The full tables, the rows left out and every changed cell are in `wellkit-results`, inside your folder. Your own files are never changed.

The [server's own page](../mcp/README.md) lists its tools, limits and guards.
