' ============================================================
' ORIGINAL SOFTWARE
'
' Creator: Randy Vickers
' Software Architect: Randy Vickers
' Copyright (c) 2026 Randy Vickers
'
' License: MIT (see the LICENSE file)
' PlainSight is distributed under the MIT License, permitting use,
' modification, redistribution, and commercial application, subject to
' preservation of the original copyright and license notices.
' ============================================================
Option Strict On

Imports System
Imports System.Collections.Generic
Imports IO = System.IO

Namespace TeaShop

    Public Interface IStock
        Function Count(name As String) As Integer
    End Interface

    Public Enum CupSize
        Small = 1
        Large = 2
    End Enum

    ''' <summary>Keeps the goods of one shop.</summary>
    Public Class Shop
        Implements IStock

        Private Const Tax As Decimal = 0.19D
        Private ReadOnly _items As New Dictionary(Of String, Decimal)
        Private _sold As Integer
        Public Property Owner As String = "Ada"
        Public Event SoldOut(name As String)

        Public Sub New(owner As String)
            Me.Owner = owner
        End Sub

        ''' <summary>Puts one thing on the shelf.</summary>
        Public Sub Add(name As String, price As Decimal)
            If String.IsNullOrEmpty(name) OrElse price <= 0 Then
                Throw New ArgumentException("nothing to add")
            End If
            _items(name) = price
        End Sub

        Public Function Count(name As String) As Integer Implements IStock.Count
            If Not _items.ContainsKey(name) Then Return 0
            Return 1
        End Function

        Public Function Total(Optional discount As Decimal = 0) As Decimal
            Dim sum As Decimal = 0
            For Each pair In _items
                sum += pair.Value * (1 + Tax)
            Next
            Return sum - discount
        End Function

        Public Function Label(price As Decimal) As String
            Select Case price
                Case Is > 100
                    Return "dear"
                Case 10 To 100
                    Return "fair"
                Case Else
                    Return $"cheap: {price:N2}"
            End Select
        End Function

        Public Sub Save(path As String)
            Try
                Using writer As New IO.StreamWriter(path)
                    For i As Integer = 0 To _items.Count - 1
                        writer.WriteLine(i & ";" & Owner)
                    Next i
                End Using
            Catch ex As IO.IOException
                Console.WriteLine("Could not save: " & ex.Message)
                Throw
            Finally
                _sold = 0
            End Try
        End Sub
    End Class

    Public Module Program
        Private Sub ShowSoldOut(name As String)
            Console.WriteLine($"{name} is sold out")
        End Sub

        Public Sub Main(args() As String)
            Dim shop As New Shop("Randy")
            AddHandler shop.SoldOut, AddressOf ShowSoldOut
            shop.Add("green tea", 4.5D)
            Dim sizes() As String = {"small", "large"}
            Dim tries As Integer = 0
            Do While tries < 3
                Dim answer = Console.ReadLine()
                If answer Is Nothing Then
                    Exit Do
                ElseIf answer = "quit" Then
                    Exit Do
                Else
                    tries += 1
                End If
            Loop
            Dim dear = Function(x As Decimal) x > 10D
            If dear(shop.Total()) Then Console.WriteLine(sizes(0))
            shop.Save("stock.txt")
        End Sub
    End Module
End Namespace
