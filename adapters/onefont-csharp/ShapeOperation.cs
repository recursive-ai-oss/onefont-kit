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

    public IEnumerable<string> Capabilities => ["shape-forced-script", "shape-inferred-script", "shape-origins", "shape-runs"];

    private readonly Dictionary<(string, int), FontFace> _faces = [];

    public void Run(Request request, Utf8JsonWriter answer)
    {
        JsonElement args = request.Args;
        if (args.TryGetProperty("runs", out JsonElement runList))
        {
            RunSequence(request, runList, answer);
            return;
        }

        bool origins = args.TryGetProperty("origins", out JsonElement o) && o.ValueKind == JsonValueKind.True;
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

        var glyphs = new List<(int Gid, int Cluster, int Ax, int Dx, int Dy, int CodePoint, int Order)>();
        foreach (ShapedClusterRange c in run.Clusters)
        {
            int cluster = unitToCp[c.Start];
            for (int k = 0; k < c.GlyphCount; k++)
            {
                ShapedGlyph g = run.Glyphs[c.GlyphStart + k];
                ShapedGlyphOrigin origin = run.Origins[c.GlyphStart + k];
                glyphs.Add((g.GlyphId, cluster, g.XAdvance, g.XOffset, g.YOffset, origin.CodePoint, origin.ShaperIndex));
            }
        }

        if (rtl)
        {
            glyphs.Reverse();
        }

        answer.WriteString("status", "ok");
        answer.WriteStartArray("glyphs");
        foreach ((int gid, int cluster, int ax, int dx, int dy, int codePoint, int order) in glyphs)
        {
            WriteGlyph(answer, gid, cluster, ax, dx, dy, origins ? (codePoint, order) : null);
        }

        answer.WriteEndArray();
    }

    private static void WriteGlyph(Utf8JsonWriter answer, int gid, int cluster, int ax, int dx, int dy, (int CodePoint, int Order)? origin)
    {
        answer.WriteStartObject();
        answer.WriteNumber("gid", gid);
        answer.WriteNumber("cluster", cluster);
        answer.WriteNumber("ax", ax);
        answer.WriteNumber("ay", 0);
        answer.WriteNumber("dx", dx);
        answer.WriteNumber("dy", dy);
        if (origin is { } o)
        {
            answer.WriteNumber("codepoint", o.CodePoint);
            answer.WriteNumber("order", o.Order);
        }

        answer.WriteEndObject();
    }

    /// <summary>
    /// <c>runs</c> (docs/ops-shape.md, Runs): each run through the code point entry point with the script carried from the
    /// run before it (the library's <c>ref</c> script), the case's code point indices as the caller's cluster values. The
    /// library lists glyphs in the shaper's order, which for a right-to-left run is logical order, so those runs are turned around.
    /// </summary>
    private void RunSequence(Request request, JsonElement runList, Utf8JsonWriter answer)
    {
        JsonElement args = request.Args;
        var options = new ShapingOptions();
        if (args.TryGetProperty("language", out JsonElement lang) && lang.ValueKind == JsonValueKind.String)
        {
            options.Language = lang.GetString();
        }

        if (args.TryGetProperty("features", out JsonElement feats))
        {
            foreach (JsonElement f in feats.EnumerateArray())
            {
                options.Features.Add(ParseFeature(f.GetString()!));
            }
        }

        List<RequestFont> fonts = request.Fonts();
        if (fonts.Count != 1)
        {
            throw new UnsupportedCase("shape takes exactly one font");
        }

        FontFace face;
        try
        {
            face = Variations.Instance(FontFace.Load(fonts[0].Data, fonts[0].Face), args);
        }
        catch (FontFormatException e)
        {
            throw new OperationError("font", e.Message);
        }

        int[] cps = request.CodePoints();
        int[] clusters = GraphemeClusters(cps, runList);

        uint script = args.TryGetProperty("script", out JsonElement sc) && sc.ValueKind == JsonValueKind.String ? OpenTypeScript(sc.GetString()!) : 0;
        answer.WriteString("status", "ok");
        answer.WriteStartArray("runs");
        foreach (JsonElement r in runList.EnumerateArray())
        {
            int start = r.GetProperty("start").GetInt32();
            int end = r.GetProperty("end").GetInt32();
            bool rtl = r.GetProperty("direction").GetString() == "rtl";
            var output = new List<CodePointGlyph>();
            try
            {
                TextShaping.ShapeCodePoints(face, cps.AsSpan(start, end - start), clusters.AsSpan(start, end - start), output, rtl, options, ref script);
            }
            catch (FontFormatException e)
            {
                throw new OperationError("font", e.Message);
            }

            if (rtl)
            {
                output.Reverse();
            }

            answer.WriteStartObject();
            if (script == 0)
            {
                answer.WriteNull("script");
            }
            else
            {
                answer.WriteString("script", IsoScript(script));
            }

            answer.WriteStartArray("glyphs");
            foreach (CodePointGlyph g in output)
            {
                WriteGlyph(answer, g.GlyphId, g.Cluster, g.XAdvance, g.XOffset, g.YOffset, null);
            }

            answer.WriteEndArray();
            answer.WriteEndObject();
        }

        answer.WriteEndArray();
    }

    /// <summary>
    /// The cluster value a paragraph layout would give each code point: the index of the first code point of its grapheme
    /// cluster, from the library's own segmentation of each run, so that a base and its marks share a cluster as the
    /// reference's clusters do.
    /// </summary>
    private static int[] GraphemeClusters(int[] cps, JsonElement runList)
    {
        int[] clusters = new int[cps.Length];
        foreach (JsonElement r in runList.EnumerateArray())
        {
            int start = r.GetProperty("start").GetInt32();
            int end = r.GetProperty("end").GetInt32();
            var text = new StringBuilder();
            var offsets = new int[end - start];
            for (int i = start; i < end; i++)
            {
                offsets[i - start] = text.Length;
                text.Append(char.ConvertFromUtf32(cps[i]));
            }

            var starts = new HashSet<int>(TextSegmentation.GetGraphemeBoundaries(text.ToString()));
            int current = start;
            for (int i = start; i < end; i++)
            {
                if (starts.Contains(offsets[i - start]))
                {
                    current = i;
                }

                clusters[i] = current;
            }
        }

        return clusters;
    }

    /// <summary>The ISO 15924 code of an OpenType script tag: the tag with its first letter capitalised, and the tags that differ from the code.</summary>
    private static string IsoScript(uint tag)
    {
        string t = new([(char)(tag >> 24), (char)((tag >> 16) & 0xFF), (char)((tag >> 8) & 0xFF), (char)(tag & 0xFF)]);
        t = t.TrimEnd(' ');
        return t switch
        {
            "lao" => "Laoo",
            "kana" => "Kana",
            _ => char.ToUpperInvariant(t[0]) + t[1..],
        };
    }

    /// <summary>
    /// The OpenType script tag for an ISO 15924 code, as the four lower-case ASCII bytes with the first most significant.
    /// OpenType names Hiragana and Katakana together <c>kana</c>, Lao <c>lao </c> and N'Ko <c>nko </c> (with a space); the common and inherited codes are no script of their own
    /// (0, which lets the library work it out from the text).
    /// </summary>
    private static uint OpenTypeScript(string iso)
    {
        string tag = iso switch
        {
            "Hira" or "Kana" => "kana",
            "Laoo" => "lao ",
            "Nkoo" => "nko ",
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
