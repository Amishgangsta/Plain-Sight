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
Attribute VB_Name = "Shop"
Option Explicit

Private Declare Sub Sleep Lib "kernel32" (ByVal dwMilliseconds As Long)

Private Const TaxRate As Double = 0.19
Private Const MaxItems As Long = 100

Public Enum ItemState
    InStock = 1
    SoldOut = 2
End Enum

Private Type Item
    Name As String
    Price As Currency
    Count As Long
End Type

Private Items(1 To 100) As Item
Private ItemCount As Long, Owner As String

' Puts a new thing on the shelf.
Public Sub AddItem(ByVal ItemName As String, ByVal Price As Currency, Optional ByVal Count As Long = 1)
    If Len(Trim$(ItemName)) = 0 Or Price < 0 Then
        Err.Raise 5, "Shop", "Name or price is wrong"
    End If
    If ItemCount >= MaxItems Then Exit Sub
    ItemCount = ItemCount + 1
    With Items(ItemCount)
        .Name = UCase$(ItemName)
        .Price = Price
        .Count = Count
    End With
End Sub

Public Function TotalValue() As Currency
    Dim i As Long, Total As Currency
    For i = 1 To ItemCount
        Total = Total + Items(i).Price * Items(i).Count
    Next i
    TotalValue = Total * (1 + TaxRate)
End Function

Public Function Describe(ByVal Index As Long) As String
    Select Case Items(Index).Count
        Case 0
            Describe = "sold out"
        Case 1 To 5
            Describe = "only a few"
        Case Is > 50
            Describe = "plenty"
        Case Else
            Describe = "in stock"
    End Select
End Function

Public Sub SaveList(ByVal Path As String)
    Dim FileNo As Integer
    Dim i As Long
    On Error GoTo Failed
    FileNo = FreeFile
    Open Path For Output As #FileNo
    For i = 1 To ItemCount
        Print #FileNo, Items(i).Name; ";"; CStr(Items(i).Price)
    Next
    Close #FileNo
    Exit Sub
Failed:
    MsgBox "Could not save: " & Err.Description, vbExclamation, "Shop"
    Resume Next
End Sub

Sub LoadList(ByVal Path As String)
    Dim FileNo As Integer, TextLine As String, Parts() As String
    If Dir(Path) = "" Then Exit Sub
    FileNo = FreeFile
    Open Path For Input As #FileNo
    Do While Not EOF(FileNo)
        Line Input #FileNo, TextLine
        Parts = Split(TextLine, ";")
        If UBound(Parts) >= 1 Then
            AddItem Parts(0), CCur(Parts(1))
        ElseIf TextLine <> "" Then
            Debug.Print "Skipped: " & TextLine
        End If
    Loop
    Close #FileNo
End Sub

Sub Main()
    Dim Answer As String
    Dim Names As Collection
    Set Names = New Collection
    Owner = Environ("USERNAME")
    LoadList App.Path & "\stock.txt"
    Do
        Answer = InputBox("New item?", "Shop")
        If Answer = "" Then Exit Do
        AddItem Answer, Price:=2.5
        Names.Add Answer
        DoEvents
    Loop
    SaveList App.Path & "\stock.txt"
    MsgBox "Total for " & Owner & ": " & Format$(TotalValue(), "0.00")
End Sub
