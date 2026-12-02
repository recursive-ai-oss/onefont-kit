using System;
using System.Collections.Generic;
using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// The one place the adapter deals with the request's <c>variations</c> argument (docs/variations.md). A request names
/// user-space axis values by tag; <see cref="FontFace.WithVariations(IEnumerable{KeyValuePair{string, float}})"/> clamps
/// them to the axis range, applies <c>avar</c> and quantises to 2.14, so the adapter passes the values through as given.
/// </summary>
internal static class Variations
{
    /// <summary>The face to answer from for the request's <c>variations</c> (absent or empty: <paramref name="face"/> itself).</summary>
    public static FontFace Instance(FontFace face, JsonElement args)
    {
        if (args.TryGetProperty("instance", out JsonElement name) && name.ValueKind == JsonValueKind.String)
        {
            // The first named instance with this name, compared ignoring case (docs/ops-parse.md).
            return face.WithNamedInstance(name.GetString()!);
        }

        if (!args.TryGetProperty("variations", out JsonElement v) || v.ValueKind != JsonValueKind.Object)
        {
            return face;
        }

        var values = new List<KeyValuePair<string, float>>();
        foreach (JsonProperty p in v.EnumerateObject())
        {
            values.Add(new KeyValuePair<string, float>(p.Name, p.Value.GetSingle()));
        }

        return values.Count == 0 || !face.IsVariable ? face : face.WithVariations(values);
    }

    /// <summary>Writes <c>instance_names</c>: each named instance's name and PostScript name (null when it has none).</summary>
    public static void WriteInstanceNames(FontFace face, Utf8JsonWriter w)
    {
        w.WriteStartArray("instance_names");
        foreach (FontNamedInstance n in face.NamedInstances)
        {
            w.WriteStartObject();
            w.WriteString("name", n.Name);
            w.WriteString("postscript_name", n.PostScriptName);
            w.WriteEndObject();
        }

        w.WriteEndArray();
    }

    /// <summary>Writes <c>variations</c>: the user-space value of every axis the face was made with.</summary>
    public static void WriteCoordinates(FontFace face, Utf8JsonWriter w)
    {
        w.WriteStartObject("variations");
        foreach (FontVariation v in face.Variations)
        {
            w.WriteNumber(v.Tag, v.Value);
        }

        w.WriteEndObject();
    }

    /// <summary>Writes <c>normalized</c>: the normalised coordinates as 2.14 integers, empty at the default instance.</summary>
    public static void WriteNormalized(FontFace face, Utf8JsonWriter w)
    {
        w.WriteStartArray("normalized");
        foreach (float c in face.GetNormalizedCoordinates())
        {
            w.WriteNumberValue((int)Math.Round(c * 16384.0));
        }

        w.WriteEndArray();
    }

    /// <summary>Writes the <c>axes</c> answer: the font's axes and named instances, empty lists for a font without <c>fvar</c>.</summary>
    public static void WriteAxes(FontFace face, Utf8JsonWriter w)
    {
        w.WriteStartObject("axes");
        w.WriteStartArray("axes");
        foreach (FontAxis a in face.Axes)
        {
            w.WriteStartObject();
            w.WriteString("tag", a.Tag);
            w.WriteString("name", a.Name);
            w.WriteNumber("min", a.Minimum);
            w.WriteNumber("default", a.Default);
            w.WriteNumber("max", a.Maximum);
            w.WriteBoolean("hidden", a.IsHidden);
            w.WriteEndObject();
        }

        w.WriteEndArray();
        w.WriteStartArray("instances");
        foreach (FontNamedInstance n in face.NamedInstances)
        {
            w.WriteStartObject();
            w.WriteString("name", n.Name);
            w.WriteStartObject("coordinates");
            for (int i = 0; i < face.Axes.Count; i++)
            {
                w.WriteNumber(face.Axes[i].Tag, n.Coordinates[i].Value);
            }

            w.WriteEndObject();
            w.WriteEndObject();
        }

        w.WriteEndArray();
        w.WriteEndObject();
    }
}
