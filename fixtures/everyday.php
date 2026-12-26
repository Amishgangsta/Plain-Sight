<?php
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
declare(strict_types=1);

namespace Teashop;

use Vendor\Log\Logger;

require_once __DIR__ . '/config.php';

const TAX = 0.19;

/** Keeps what the shop sells. */
class Shop implements Countable
{
    private array $stock = [];

    public function __construct(private readonly string $owner)
    {
    }

    /** Puts things on the shelf. */
    public function add(string $name, int $count = 1): void
    {
        if ($count <= 0) {
            throw new InvalidArgumentException('nothing to add');
        }
        $this->stock[$name] = ($this->stock[$name] ?? 0) + $count;
    }

    public function count(): int
    {
        return count($this->stock);
    }

    public function all(): array
    {
        return $this->stock;
    }

    public function missing(): array
    {
        return array_filter($this->stock, fn($count) => $count === 0);
    }
}

function load(Shop $shop, string $file): bool
{
    if (!file_exists($file)) {
        return false;
    }
    foreach (file($file) as $line) {
        $parts = explode(',', trim($line));
        if (count($parts) < 2) {
            continue;
        }
        try {
            $shop->add($parts[0], (int) $parts[1]);
        } catch (InvalidArgumentException $e) {
            error_log("bad line: {$e->getMessage()}");
        }
    }
    return true;
}

function describe(string $size): string
{
    return match ($size) {
        'small', 'tiny' => 'Small',
        default => ucfirst($size),
    };
}

$shop = new Shop('Randy');
$ok = load($shop, 'stock.csv');
if (!$ok) {
    echo "No stock file found\n";
}
$total = 0;
foreach ($shop->all() as $name => $count) {
    $total += $count;
}
?>
<h1>Stock</h1>
<ul>
<?php foreach ($shop->all() as $name => $count): ?>
    <li><?= htmlspecialchars($name) ?>: <?= $count ?></li>
<?php endforeach; ?>
</ul>
<?php if ($total === 0): ?>
    <p>The shelves are empty.</p>
<?php else: ?>
    <p><?= $total ?> things, <?= describe('small') ?> shop.</p>
<?php endif; ?>
