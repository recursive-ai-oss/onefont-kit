using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// <c>shape</c> (docs/ops-shape.md): one text in one font, shaped as a single run. The library works in UTF-16 and
/// returns clusters in logical order, so the adapter converts to the kit's form: cluster starts become code point
/// indices, and a right-to-left run is turned around so the glyphs come in the order the reference prints them
/// (visual order). The request's <c>script</c> is passed as <see cref="ShapingOptions.Script"/>, so the whole run is
/// shaped as that script, as the reference does.
/// </summary>
internal sealed class ShapeOperation : IOperation
{
    public string Name => "shape";

    private readonly Dictionary<(string, int), FontFace> _faces = [];

    public void Run(Request request, Utf8JsonWriter answer)
    {
        JsonElement args = request.Args;
        bool rtl = args.GetProperty("direction").GetString() switch
        {
            "ltr" => false,
            "rtl" => true,
            string other => throw new UnsupportedCase($"direction {other}"),
            _ => throw new UnsupportedCase("no direction"),
        };

        List<RequestFont> fonts = request.Fonts();
        if (fonts.Count != 1)
        {
            throw new UnsupportedCase("shape takes exactly one font");
        }

        var options = new ShapingOptions();
        if (args.TryGetProperty("language", out JsonElement lang) && lang.ValueKind == JsonValueKind.String)
        {
            options.Language = lang.GetString();
        }

        if (args.TryGetProperty("script", out JsonElement script) && script.ValueKind == JsonValueKind.String)
        {
            options.Script = OpenTypeScript(script.GetString()!);
        }

        if (args.TryGetProperty("features", out JsonElement feats))
        {
            foreach (JsonElement f in feats.EnumerateArray())
            {
                options.Features.Add(ParseFeature(f.GetString()!));
            }
        }

        int[] cps = request.CodePoints();
        var text = new StringBuilder(cps.Length * 2);
        // unitToCp[u] is the index of the code point that UTF-16 unit u belongs to (a pair's second unit
        // maps to the same code point).
        var unitToCp = new List<int>(cps.Length * 2);
        for (int i = 0; i < cps.Length; i++)
        {
            int before = text.Length;
            if (cps[i] >= 0x10000)
            {
                text.Append(char.ConvertFromUtf32(cps[i]));
            }
            else
            {
                text.Append((char)cps[i]);
            }

            for (int u = before; u < text.Length; u++)
            {
                unitToCp.Add(i);
            }
        }

        RequestFont font = fonts[0];
        if (!_faces.TryGetValue((font.Path, font.Face), out FontFace? face))
        {
            try
            {
                face = FontFace.Load(font.Data, font.Face);
            }
            catch (FontFormatException e)
            {
                throw new OperationError("invalid-font", e.Message);
            }

            _faces[(font.Path, font.Face)] = face;
        }

        var run = new ShapedRun();
        try
        {
            face = Variations.Instance(face, args);
            TextShaping.ShapeRun(text.ToString(), face, run, rtl, options);
        }
        catch (FontFormatException e)
        {
            throw new OperationError("invalid-font", e.Message);
        }
        catch (ArgumentException e)
        {
            // The library refuses a run longer than TextShaping.MaxRunLength with an ArgumentException.
            throw new OperationError("limit", e.Message);
        }

        var glyphs = new List<(int Gid, int Cluster, int Ax, int Dx, int Dy)>();
        foreach (ShapedClusterRange c in run.Clusters)
        {
            int cluster = unitToCp[c.Start];
            foreach (ShapedGlyph g in run.GlyphsOf(c))
            {
                glyphs.Add((g.GlyphId, cluster, g.XAdvance, g.XOffset, g.YOffset));
            }
        }

        if (rtl)
        {
            glyphs.Reverse();
        }

        answer.WriteString("status", "ok");
        answer.WriteStartArray("glyphs");
        foreach ((int gid, int cluster, int ax, int dx, int dy) in glyphs)
        {
            answer.WriteStartObject();
            answer.WriteNumber("gid", gid);
            answer.WriteNumber("cluster", cluster);
            answer.WriteNumber("ax", ax);
            answer.WriteNumber("ay", 0);
            answer.WriteNumber("dx", dx);
            answer.WriteNumber("dy", dy);
            answer.WriteEndObject();
        }

        answer.WriteEndArray();
    }

    /// <summary>
    /// The OpenType script tag for an ISO 15924 code, as the four lower-case ASCII bytes with the first most significant.
    /// OpenType names Hiragana and Katakana together <c>kana</c> and Lao <c>lao </c> (with a space); the common and inherited codes are no script of their own
    /// (0, which lets the library work it out from the text).
    /// </summary>
    private static uint OpenTypeScript(string iso)
    {
        string tag = iso switch
        {
            "Hira" or "Kana" => "kana",
            "Laoo" => "lao ",
            "Zyyy" or "Zinh" or "Zzzz" => "",
            _ => iso.ToLowerInvariant(),
        };
        if (tag.Length == 0)
        {
            return 0;
        }

        if (tag.Length != 4)
        {
            throw new UnsupportedCase($"script {iso}");
        }

        return ((uint)tag[0] << 24) | ((uint)tag[1] << 16) | ((uint)tag[2] << 8) | tag[3];
    }

    /// <summary>A feature in the kit's syntax: <c>tag</c>, <c>+tag</c>, <c>-tag</c> or <c>tag=value</c>.</summary>
    private static FontFeature ParseFeature(string spec)
    {
        int value = 1;
        string s = spec;
        if (s.StartsWith('-'))
        {
            value = 0;
            s = s[1..];
        }
        else if (s.StartsWith('+'))
        {
            s = s[1..];
        }

        int eq = s.IndexOf('=', StringComparison.Ordinal);
        if (eq >= 0)
        {
            value = int.Parse(s[(eq + 1)..], CultureInfo.InvariantCulture);
            s = s[..eq];
        }

        return new FontFeature(s, value);
    }
}
