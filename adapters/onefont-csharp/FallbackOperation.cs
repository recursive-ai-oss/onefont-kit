using System;
using System.Collections.Generic;
using System.Text;
using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// <c>fallback</c> (docs/ops-fallback.md): the runs of one font that <see cref="FontFallbackChain"/> assigns.
/// The text is shaped through the chain and the clusters are merged by face; the chain's UTF-16 cluster
/// offsets are converted to code point indices.
/// </summary>
internal sealed class FallbackOperation : IOperation
{
    public string Name => "fallback";

    public IEnumerable<string> Capabilities => ["fallback-shape"];

    public void Run(Request request, Utf8JsonWriter answer)
    {
        int[] cps = request.CodePoints();
        var faces = new List<FontFace>();
        foreach (RequestFont font in request.Fonts())
        {
            try
            {
                faces.Add(FontFace.Load(font.Data, font.Face));
            }
            catch (FontFormatException e)
            {
                throw new OperationError("invalid-font", e.Message);
            }
        }

        if (faces.Count == 0)
        {
            throw new UnsupportedCase("no fonts");
        }

        var text = new StringBuilder(cps.Length * 2);
        var unitToIndex = new List<int>(cps.Length * 2 + 1);
        for (int i = 0; i < cps.Length; i++)
        {
            unitToIndex.Add(i);
            if (cps[i] >= 0x10000)
            {
                text.Append(char.ConvertFromUtf32(cps[i]));
                unitToIndex.Add(-1);
            }
            else if (cps[i] is >= 0xD800 and <= 0xDFFF)
            {
                throw new UnsupportedCase("a lone surrogate (the library shapes it as U+FFFD)");
            }
            else
            {
                text.Append((char)cps[i]);
            }
        }

        unitToIndex.Add(cps.Length);

        // `args.shape` (docs/ops-fallback.md, Shaped output): the direction, language and features of every run.
        bool shapeAsked = request.Args.TryGetProperty("shape", out JsonElement shape) && shape.ValueKind == JsonValueKind.Object;
        bool rtl = shapeAsked && shape.GetProperty("direction").GetString() == "rtl";
        ShapingOptions? options = shapeAsked ? Options(shape) : null;

        var runs = new List<(int Start, int End, int Face)>();
        var runGlyphs = new List<List<(int Gid, int Cluster, int Ax, int Dx, int Dy)>>();
        if (cps.Length > 0)
        {
            FontFallbackChain chain;
            try
            {
                chain = new FontFallbackChain(faces);
            }
            catch (ArgumentException e)
            {
                // A chain holds at most FontFallbackChain.MaxFaces faces.
                throw new OperationError("limit", e.Message);
            }

            var shaped = new ShapedRun();
            try
            {
                chain.ShapeRun(text.ToString(), shaped, rtl, options);
            }
            catch (FontFormatException e)
            {
                throw new OperationError("invalid-font", e.Message);
            }
            catch (ArgumentException e)
            {
                throw new OperationError("limit", e.Message);
            }
            foreach (ShapedClusterRange cluster in shaped.Clusters)
            {
                int start = Index(unitToIndex, cluster.Start);
                int end = Index(unitToIndex, cluster.Start + cluster.Length);
                if (runs.Count > 0 && runs[^1].Face == cluster.FaceIndex)
                {
                    runs[^1] = (runs[^1].Start, end, cluster.FaceIndex);
                }
                else
                {
                    runs.Add((start, end, cluster.FaceIndex));
                    runGlyphs.Add([]);
                }

                foreach (ShapedGlyph g in shaped.GlyphsOf(cluster))
                {
                    runGlyphs[^1].Add((g.GlyphId, start, g.XAdvance, g.XOffset, g.YOffset));
                }
            }
        }

        answer.WriteString("status", "ok");
        answer.WriteStartArray("runs");
        foreach ((int start, int end, int face) in runs)
        {
            answer.WriteStartArray();
            answer.WriteNumberValue(start);
            answer.WriteNumberValue(end);
            answer.WriteNumberValue(face);
            answer.WriteEndArray();
        }

        answer.WriteEndArray();
        if (shapeAsked)
        {
            answer.WriteStartArray("run_glyphs");
            foreach (List<(int Gid, int Cluster, int Ax, int Dx, int Dy)> glyphs in runGlyphs)
            {
                // The library keeps clusters in logical order; a right-to-left run is listed in display order.
                if (rtl)
                {
                    glyphs.Reverse();
                }

                answer.WriteStartArray();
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

            answer.WriteEndArray();
        }
    }

    private static ShapingOptions Options(JsonElement shape)
    {
        var options = new ShapingOptions();
        if (shape.TryGetProperty("language", out JsonElement lang) && lang.ValueKind == JsonValueKind.String)
        {
            options.Language = lang.GetString();
        }

        if (shape.TryGetProperty("features", out JsonElement feats))
        {
            foreach (JsonElement f in feats.EnumerateArray())
            {
                string spec = f.GetString()!;
                int value = 1;
                if (spec.StartsWith('-'))
                {
                    value = 0;
                    spec = spec[1..];
                }
                else if (spec.StartsWith('+'))
                {
                    spec = spec[1..];
                }

                int eq = spec.IndexOf('=', StringComparison.Ordinal);
                if (eq >= 0)
                {
                    value = int.Parse(spec[(eq + 1)..], System.Globalization.CultureInfo.InvariantCulture);
                    spec = spec[..eq];
                }

                options.Features.Add(new FontFeature(spec, value));
            }
        }

        return options;
    }

    private static int Index(List<int> unitToIndex, int unit)
    {
        int index = unitToIndex[unit];
        if (index < 0)
        {
            throw new OperationError("other", $"a cluster boundary falls inside a surrogate pair at UTF-16 offset {unit}");
        }

        return index;
    }
}
