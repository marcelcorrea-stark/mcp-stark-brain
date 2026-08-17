# Cursor plugin wrapper for mcp-stark-brain

This folder packages the `stark-brain` MCP server as a **local Cursor plugin**
purely so it can show a custom icon in Cursor's *Tools & MCP* / "Installed MCP
Servers" list (the same way official plugins like `github` show their logo).
It does not replace or change the actual Python server built in [`../`](../) —
it just wraps the same `mcp.json` entry inside a plugin manifest that has a
`logo` field.

> This is optional and purely cosmetic. If you don't care about the icon, keep
> using the plain `mcp.json` entry from the main [README](../README.md#6-install-the-mcp-in-the-ide)
> instead — it's simpler and has one less moving part.

## What's here

```
cursor-plugin/
├── .cursor-plugin/
│   ├── plugin.json       # manifest: name, description, logo
│   └── marketplace.json  # required by "From Local Repo" (see step 3)
├── mcp.json               # the same "stark-brain" server entry
└── assets/
    └── logo.png           # <- put your custom icon here (see below)
```

> `marketplace.json` is required only for the "From Local Repo" UI flow
> (step 3). Cursor treats "From Local Repo" as adding a **marketplace**
> (a catalog that can list one or more plugins), not a single plugin
> directly — it looks for `.cursor-plugin/marketplace.json` (or
> `.claude-plugin/marketplace.json`) at the root of the folder you point
> it to, and errors with *"No marketplace manifest found"* if it's
> missing. Here the marketplace just lists this one plugin, with
> `"source": "."` pointing back at this same folder's `plugin.json`.

## 1. Logo

[`assets/logo.png`](assets/logo.png) is already in place (121x121 PNG) and
referenced by `logo` in [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json).
To swap it, replace that file (keep it square) or point `logo` to a different
relative path inside this folder.

## 2. Package it (sync version + strip secrets + init local git repo)

Run from the repo root:

```bash
./scripts/package_plugin.sh
```

This syncs `plugin.json`'s `version` with `pyproject.toml`, moves any real PAT
out of `mcp.json` into a gitignored `cursor-plugin/mcp.local.json`, and
`git init`/commits `cursor-plugin/` **as its own local-only repo** (no
remote is ever added; the script refuses to run if one exists). Re-run it
any time you change the plugin (bumps version, adds a new commit).

## 3. Install the plugin

Cursor Desktop's `Customize` panel has a "From Local Repo" option (Plugins
tab -> `+ Add` -> `From Local Repo`) that expects a path to a local git
repository containing a `.cursor-plugin/marketplace.json` — exactly what the
script above produces (it also creates `marketplace.json`, see "What's here"
above). Point it to:

```
<repo-root>/cursor-plugin
```

This adds the **marketplace** first; the `mcp-stark-brain` plugin inside it
still shows up as not-yet-installed. Find it in the marketplace's plugin list
and click **Install** on it explicitly — adding the marketplace alone doesn't
activate the MCP server.

If your Cursor version doesn't show the "From Local Repo" option at all, fall
back to the older manual mechanism instead:

```bash
mkdir -p ~/.cursor/plugins/local
ln -s "$(pwd)/cursor-plugin" ~/.cursor/plugins/local/mcp-stark-brain
```

(Don't use both at once — pick one, otherwise Cursor may see the plugin
twice.)

After installing, put your real PAT back (the script kept it for you in
`cursor-plugin/mcp.local.json`, which is gitignored) into whichever
`mcp.json` Cursor ends up using for the installed plugin, replacing
`<your-personal-PAT-fine-grained-or-classic>` (see the main
[README, section 3](../README.md#3-generate-your-github-pat)).

## 4. If you already added `stark-brain` manually before

Remove the manual entry from your global `~/.cursor/mcp.json` (or project
`.cursor/mcp.json`) first — having the same server name defined in two places
can cause duplicates or conflicts in the Tools & MCP list.

## 5. Reload Cursor

A plain "Reload Window" is often not enough (see the main
[README, section 7](../README.md#7-updating-an-already-installed-mcp) for why).
Restart Cursor fully (`Cmd+Q` then reopen), then check *Tools & MCP* for the
`mcp-stark-brain` plugin and its icon.

## Known limitation

Cursor's documented `logo` resolution is built around **published** plugins
(relative paths resolve to `raw.githubusercontent.com` for a public repo +
commit). Whether the loader also renders `logo` for a purely **local,
unpublished** plugin like this one isn't guaranteed by the docs — validate in
practice. If the icon doesn't show up after a full restart, the tools should
still work normally; you've just lost the cosmetic icon, and can fall back to
the plain `mcp.json` installation method instead.
