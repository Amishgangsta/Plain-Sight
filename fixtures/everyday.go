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
package main

import (
	"errors"
	"fmt"
	"os"
	"strconv"
	"strings"
	"sync"
)

const (
	Small = iota + 1
	Large
)

// Shop keeps what the shop sells.
type Shop struct {
	sync.Mutex
	Owner string `json:"owner"`
	stock map[string]int
}

type Describer interface {
	Describe(size int) string
}

var errEmpty = errors.New("nothing to add")

// NewShop opens a shop with empty shelves.
func NewShop(owner string) *Shop {
	return &Shop{Owner: owner, stock: make(map[string]int)}
}

// Add puts things on the shelf.
func (s *Shop) Add(name string, count int) error {
	if count <= 0 {
		return errEmpty
	}
	s.Lock()
	defer s.Unlock()
	s.stock[name] += count
	return nil
}

func (s *Shop) Describe(size int) string {
	switch size {
	case Small:
		return "small"
	case Large:
		return "large"
	default:
		return "?"
	}
}

func (s *Shop) Load(path string) (int, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return 0, fmt.Errorf("read %s: %w", path, err)
	}
	lines := strings.Split(string(data), "\n")
	added := 0
	for _, line := range lines {
		name, number, found := strings.Cut(line, ",")
		if !found {
			continue
		}
		count, err := strconv.Atoi(strings.TrimSpace(number))
		if err != nil {
			fmt.Println("bad number:", number)
			continue
		}
		if err := s.Add(name, count); err == nil {
			added++
		}
	}
	return added, nil
}

func (s *Shop) Missing() []string {
	var gone []string
	for name, count := range s.stock {
		if count == 0 {
			gone = append(gone, name)
		}
	}
	return gone
}

func main() {
	shop := NewShop("Randy")
	double := func(n int) int { return n * 2 }
	for i := 1; i < len(os.Args); i++ {
		shop.Add(os.Args[i], double(1))
	}
	if _, err := shop.Load("stock.csv"); err != nil {
		fmt.Println(err)
		os.Exit(1)
	}
	if price, ok := shop.stock["tea"]; ok && price > 0 {
		fmt.Printf("tea: %d\n", price)
	}
	fmt.Println(len(shop.Missing()), "missing,", shop.Describe(Small))
}
