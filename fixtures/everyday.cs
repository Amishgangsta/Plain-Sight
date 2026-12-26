// ============================================================
// ORIGINAL SOFTWARE
//
// Creator: Randy Vickers
// Software Architect: Randy Vickers
// Copyright (c) 2026 Randy Vickers
//
// License: MIT (see the LICENSE file)
// PlainSight is distributed under the MIT License, permitting use,
// modification, redistribution, and commercial application, subject to
// preservation of the original copyright and license notices.
// ============================================================
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;

namespace Store;

/// <summary>Something the shop sells.</summary>
public record Item(string Name, decimal Price);

public interface IStock
{
    Task<int> CountAsync(string name);
}

public class Shop : IStock
{
    private readonly Dictionary<string, List<Item>> _items = new();
    public string Owner { get; set; } = "Ada";
    public decimal Total => _items.Values.SelectMany(l => l).Sum(i => i.Price);
    public event EventHandler? Changed;

    public Shop(string owner) => Owner = owner;

    public void Add(Item item)
    {
        if (item is null) throw new ArgumentNullException(nameof(item));
        if (!_items.TryGetValue(item.Name, out var list))
        {
            list = new List<Item>();
            _items[item.Name] = list;
        }
        list.Add(item);
        Changed?.Invoke(this, EventArgs.Empty);
    }

    public async Task<int> CountAsync(string name)
    {
        await Task.Delay(10);
        return _items.TryGetValue(name, out var list) ? list.Count : 0;
    }

    public string Label(Item item) => item.Price switch
    {
        > 100 => "expensive",
        0 => "free",
        _ => $"{item.Name}: {item.Price:C}"
    };

    public void Save(string path)
    {
        using var writer = new StreamWriter(path);
        try
        {
            foreach (var (name, list) in _items)
                writer.WriteLine($"{name} {list.Count}");
        }
        catch (IOException e) when (e.HResult != 0)
        {
            Console.Error.WriteLine(e.Message);
            throw;
        }
        finally
        {
            writer.Flush();
        }
    }
}

public static class Program
{
    public static async Task Main(string[] args)
    {
        var shop = new Shop("Randy");
        for (int i = 0; i < args.Length; i++)
            shop.Add(new Item(args[i], i * 10m));
        Console.WriteLine(await shop.CountAsync("tea"));
        shop.Save("shop.txt");
    }
}
