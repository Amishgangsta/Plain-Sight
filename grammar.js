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
// Fits translated phrases together. A translated sentence is built from parts, and in most languages a part changes
// with its place: German moves the verb to the end after "wenn" and says "den Text" after "enthält", Polish and Russian
// change the endings of nouns, "de el archivo" becomes "del archivo", and Japanese says "開けなかった場合" but
// "空の場合". Only the words of the catalogue change. Names, numbers, quoted text and code from the source never do.
//
// shape() gives a wording in the form its place asks for, and the form each of its own slots asks for.
// join() puts the finished parts into it. Forms: sub (clause after wenn, ob, solange, bis), acc, dat, gen, ins, loc.
const GRAMMAR=(()=>{
 const list=s=>new Set(s.trim().split(/\s+/))
 const SLOT=/\{(\d)\}/g
 // The word before a slot in the English wording tells "z" (from) and "z" (with) apart.
 const english=(key,i)=>key.match(new RegExp('([A-Za-z’]+)[ (]*\\{[enimv]?'+i+'\\}'))?.[1].toLowerCase()||''
 const last=before=>before.match(/([\p{L}-]+)[\s(„“«]*$/u)?.[1].toLowerCase()||''

 // ---- German
 const FINITE=list(`ist sind war waren hat haben hatte wird werden wurde enthält beginnt endet passt liegt fehlt existiert steht gibt kann können darf
  muss soll konnte liefert besteht gehört kommt gilt lässt hält bleibt sieht unterstützt entspricht überschneidet unterscheidet zeigt verweist läuft
  geht trifft schlägt gelingt scheitert stimmt findet braucht nennt trägt nutzt verwendet erreicht folgt schließt teilt bietet erfüllt antwortet`)
 const PLURAL=/(?:en|teile|werte|elemente|einträge|ergebnisse|module|ordner|parameter|programme|prozesse|punkte|schlüssel|paare|schritte|stücke|untertitel|dienste|attribute|fehler|treffer|skripte|zeichen|objekte|befehle|pfade|blöcke|texte|bytes|bits|threads|tests|skripts|links|tags|jobs)$/i
 const WEAK=/(?:name|buchstabe|operand|quotient|exponent|kunde)$/i
 const MASCULINE=list(`Absatz Abschnitt Artikel Begriff Bereichsfehler Block Buchstabe Compiler Datensatz Eintrag Fehler Fortschrittsbalken Gruppentitel
  Hinweis Kasten Kommentar Laufzeitfehler Link Listeneintrag Logikfehler Menüeintrag Name Nullzeiger Parameter Platz Rahmen Registerreiter Schalter
  Schieberegler Schlüssel Seitenrahmen Speicher Sprung Suchteil Tabellentitel Teil Text Tonspieler Typ Variablenname Verweis Videospieler
  Wahr-oder-falsch-Wert Wert Zeiger Zeilenumbruch Zeitgeber Überlauffehler Befehl Pfad Aufruf Rest Zähler Kanal Prozess Ordner Dateiname`)
 const ENDS={
  acc:{der:'den',ein:'einen',kein:'keinen',dieser:'diesen',jeder:'jeden'},
  dat:{der:'dem',das:'dem',ein:'einem',kein:'keinem',dieser:'diesem',dieses:'diesem',jeder:'jedem',jedes:'jedem',eine:'einer',keine:'keiner',jede:'jeder'}
 }
 // A clause: who or what, the finite verb, the rest. A relative clause of the subject keeps its own verb.
 const CLAUSE_DE=new RegExp('^(\\{\\d\\}(?: \\([^()]*\\)| und \\{\\d\\})?|(?:der|die|das|es|dies|diese|dieser|dieses|ein|eine|kein|keine|keiner|keines|jeder|jede|jedes|alle|beide|nichts|etwas|man|sie|er|mindestens|höchstens|nur|genau|\\p{Lu}[\\p{L}-]*)(?: [^,:;]*?)??(?:, (?:in |an |auf |mit |zu )?(?:der|die|das|den|dem|deren|dessen) [^,]*,)?) ('+[...FINITE].join('|')+')((?=[ ,:;]).*)?$','su')
 // The verb goes to the end of its own clause: before a comma, a colon or a closing remark in brackets.
 function verbLast(rest){
  const [,verb,after]=rest.match(/^ (\p{L}+)(.*)$/su)
  const next=after.match(new RegExp('^(.*?) (oder|und|aber) (?=(?:'+[...FINITE].join('|')+') )','su'))
  if(next)return verbLast(' '+verb+next[1])+' '+next[2]+verbLast(after.slice(next[0].length-1))
  const cut=after.search(/, (?!\S+ (?:oder|und) )|[:;]|[ ]\([^()]*\)$/u)
  const now=cut<0?after:after.slice(0,cut),later=cut<0?'':after.slice(cut)
  const look=now.match(/^( nicht)? aus (wie .+)$/)
  if(look)return `${look[1]||''} ${look[2]} aus${verb}${later}`
  return now+(!/^(?:ist|sind|war|waren|wird|werden|wurde|hat|haben|hatte)$/.test(verb)&&/ (?:durch|aus|an|auf|ab|ein|vor|zu|zurück|weiter|fest|statt|über|weg|fort)$/.test(now)?verb:' '+verb)+later
 }
 function german(cell,form){
  if(form==='sub'){
   cell=cell.replace(/oder einer von beiden ist (keine Zahl)/,'oder einer von beiden $1 ist')
   const m=cell.replace(/^es (?=wurden? )/,'').match(/^wurde/.test(cell.slice(3))&&cell.startsWith('es ')?/^()(wurden?)( .*)$/:CLAUSE_DE)
   return m?(m[1]+verbLast(' '+m[2]+(m[3]||''))).trim():cell
  }
  if(form!=='acc'&&form!=='dat')return cell
  if(form==='dat'&&/^das, was /.test(cell))return 'dem'+cell.slice(3)
  if(form==='dat'&&/^(?:etwas|nichts) \p{Lu}\p{L}+es(?!\p{L})/u.test(cell))return cell.replace(/es(?!\p{L})/u,'em')
  const m=cell.match(/^(der|die|das|ein|eine|kein|keine|dieser|diese|dieses|jeder|jede|jedes|alle) (.*)$/s)
  if(!m)return form==='dat'?cell.replace(/^((?:ersten |letzten |kleineren |größeren )?)(\p{Lu}[\p{L}-]+)(?= |$)/u,(all,a,w)=>a+(PLURAL.test(w)&&!/[ns]$/.test(w)?w+'n':w)):cell
  const words=m[2].split(/( )/)
  // The noun this is about: the first capital letter that follows the article or its adjectives.
  let at=words.findIndex(w=>/^(?:\d+-)?\p{Lu}/u.test(w))
  const name=words.findIndex((w,i)=>/^\{\d\}(?:-|$)/.test(w)&&words.slice(0,i).every(x=>x===' '||/^\p{Ll}+(?:e|er|es|en)$/u.test(x)))
  if(name>=0&&(at<0||name<at)&&!/^\{\d\}-/.test(words[name])&&!/(?:^| )(?:in|aus|an|bei|um|zu|unter|durch|seit|von|für|nach|mit)$/.test(m[2].slice(0,m[2].indexOf(words[name])).trim()))at=name
  if(at===name&&name>=0&&/^die$/.test(m[1])&&/^\p{Lu}/u.test(words[name+2]||''))at=name+2
  const noun=at<0?'':words[at].replace(/^\{\d\}-/,'').replace(/[,;:.]$/,'')
  const adjectives=words.slice(0,at<0?0:at).filter(w=>/^\p{Ll}/u.test(w))
  const definite=!/^(?:ein|kein)/.test(m[1])
  const many=m[1]==='alle'||(m[1]==='die'||m[1]==='diese'||m[1]==='keine')&&(PLURAL.test(noun)||/^(?:ersten|letzten|untersten|obersten|beiden|übrigen|anderen|nächsten)$/.test(adjectives[0]||''))
  const he=/^(?:der|dieser|jeder)$/.test(m[1])||/^(?:ein|kein)$/.test(m[1])&&(adjectives.length?/er$/.test(adjectives[0]):MASCULINE.has(noun))
  if(form==='acc'&&!he)return cell
  let article=ENDS[form][m[1]]||m[1]
  if(form==='dat'&&many)article={die:'den',diese:'diesen',keine:'keinen',alle:'allen'}[m[1]]
  else if(form==='dat')article={die:'der',diese:'dieser'}[m[1]]||article
  const small=/^(?:in|aus|an|bei|um|zu|unter|durch|seit|von|für|nach|mit|vom|zum|zur|der|die|das|den|dem|nur|einem|einer|eines|sehr|noch|nie|wie|je|hier|dort|bisher|zuletzt|zuerst|über)$/
  for(let i=0;i<(at<0?0:at);i++)if(/^\p{Ll}{3,}(?:e|er|es)$/u.test(words[i])&&!small.test(words[i]))words[i]=words[i].replace(definite?/e$/:/(?:er|es|e)$/,'en')
  if(at>=0&&at!==name){
   if(he&&WEAK.test(noun))words[at]=words[at].replace(noun,noun+'n')
   if(form==='dat'&&many&&!/[ns]$/.test(noun))words[at]=words[at].replace(noun,noun+'n')
  }
  return article+' '+words.join('')
 }
 // "{0} ausführen", "{0} auf {1} setzen": the words up to the next comma end in what is done, so {0} is what it is done to.
 const NOTDO=/^(?:unten|oben|neben|gegen|wegen|zwischen|ersten|letzten|beiden|allen|einen|den|jeden|keinen|diesen|innen|außen|hinten|vielen|anderen|eigenen|wenigen|neuen|passenden|genannten|folgenden|gelesen|gegeben|gefunden|geschrieben|geschlossen|genommen|angegeben|enthalten|worden|vorhanden|verbunden|dessen|deren|davon)$/
 const HAS_FINITE=new RegExp('(?<![\\p{L}])(?:'+[...FINITE].join('|')+')(?![\\p{L}])','u')
 const doneTo=after=>{
  let part=after.replace(/ \([^()]*\)/g,'')
  part=(part.match(/^, (?:das|die|für) [^,]*, (.*)$/s)?.[1]??part).match(/^[^,:;.]*/)[0]
  const word=part.match(/(?<!\p{L})(\p{Ll}+(?:en|ern|eln|tun))$/u)?.[1]
  return !!word&&!NOTDO.test(word)&&!HAS_FINITE.test(part)
 }
 const TOWARDS=/(?:schreiben|umwandeln|umgewandelt|einfügen|eintragen|laden|kopieren|verschieben|legen|teilen|zerlegen|umbenennen|ändern|geändert|setzen|gesetzt|setzt|übertragen|aufnehmen|wechseln|übersetzen|packen|stellen|warten|prüfen|runden|gerundet|zeigt|zeigen|verweist|zugreifen|beschränken|begrenzen|reagieren|verteilen|anwenden|erweitern|erweitert|kürzen|gekürzt|übergeben|übergibt|senden|sendet|anhängen|angehängt|hängen|weitergeben|binden|schicken|anfügen|reichen|einreihen|umleiten|hinzufügen|einlesen|stecken|springen|achten|hören)/
 const FINITE_NEXT=new RegExp('^[^,:;.]* (?:'+[...FINITE].join('|')+')(?!\\p{L})','u')
 function needGerman(cell,key,before,i){
  const w=last(before),after=cell.slice(before.length+3)
  // "In {0} {1} speichern", "dass {0} {1} enthält": the second one is what is stored or contained.
  if(/\} $/.test(before))return /^ (?:nicht |genau |auch )*(?:enthält|hat|besteht|erreicht|auslöst|trägt|liefert|meldet)(?!\p{L})/u.test(after)||doneTo(after)?'acc':''
  if(/^(?:kann|können|darf|dürfen|muss|müssen|soll)$/.test(w)&&doneTo(after)||/ teilen sich $/.test(before))return 'acc'
  if(!before||/[,;.] $/.test(before)||/^(?:dann|und|oder|sonst|danach|zuerst|jetzt|immer|ende|stattdessen|weiter|auch|programms|millisekunden|sekunden|minuten)$/.test(w))return doneTo(after)?'acc':''
  if(/auslösen: $/.test(before))return 'acc'
  if(/[:„“"]\s*$/.test(before))return ''
  if(/^(?:wenn|ob|solange|falls|sobald|weil|dass|damit|nachdem|bevor|sofern)$/.test(w)||w==='wo'&&english(key,i)==='where'||w==='bis'&&/until/i.test(key))return FINITE_NEXT.test(after)?'':'sub'
  if(w==='gleich'||w==='ungleich')return 'dat'
  if(/^(?:mit|von|aus|zu|bei|nach|seit|außer|gegenüber|samt|hinter|vor|neben|zwischen|unter|ab)$/.test(w))return 'dat'
  if(/^(?:für|durch|ohne|gegen|um|bis)$/.test(w))return 'acc'
  if(/^(?:in|auf|an|über)$/.test(w)){
   const to=/^(?:into|onto|to|until|over|for)$/.test(english(key,i))||TOWARDS.test(cell.slice(before.length))
   return to&&!/^Aufruf/i.test(cell)?'acc':w==='über'?'acc':'dat'
  }
  if(/^(?:enthält|hat|bekommt|erhält|liefert|nennt|gibt|nimmt|braucht|verwendet|hält|bietet|bewahrt|findet|stellt|zeigt|schreibt|benutzt|kennt|startet|ruft|öffnet|liest|sucht|ändert|ersetzt|prüft|setzt|trägt|übergibt|ergänzt|zählt|summiert|meldet|sendet|entfernt|löscht|speichert|kopiert|gruppiert|erzeugt)$/.test(w))return 'acc'
  if(w==='als'&&!/than/.test(key)&&/(?:speichern|behandeln|lesen|gelesen|zurückgeben|verwenden|nehmen|ausgeben)/.test(cell))return 'acc'
  return ''
 }

 // ---- Russian and Polish: the first words of a phrase, up to its noun, take the ending. Order: gen dat acc ins loc.
 const ORDER=['gen','dat','acc','ins','loc']
 const table=(text,make)=>{const m=new Map();for(const line of text.trim().split(/\s*[\n;]\s*/)){const [word,...rest]=line.trim().split(/\s+/);m.set(word,make(word,...rest))}return m}
 const RU={
  he:table(`абзац абзац- ем;адрес;арктангенс;атрибут;аудиоплеер;байт;бит;блок;вариант;ввод;веб-адрес;вид;видеоплеер;возврат;вызов;выбор;вывод;выход;год;график;диапазон;документ;заголовок заголовк-;запрос;звук;знак;значок значк-;идентификатор;индекс;индикатор;источник;канал;класс;ключ;код;комментарий комментари-;контекст;косинус;курсор;кусок куск-;логарифм;маркер;массив;месяц месяц- ем;метод;номер;объект;оператор;ответ;отрезок отрезк-;остаток остатк-;пакет;параметр;перевод;перенос;переход;ползунок ползунк-;порядок порядк-;посредник;поток;пример;пробел;прямоугольник;промежуток промежутк-;процесс;пункт;путь пут- ём;раздел;размер;ранг;результат;рисунок рисунк-;сеанс;секрет;сертификат;сигнал;символ;синус;случай случа-;список списк-;столбец столбц- ом;счётчик;таймер;тангенс;текст;термин;тип;токен;триггер;угол угл-;флаг;флажок флажк-;формат;фрагмент;фрейм;цвет;час;шаблон;шаг;элемент;файл;корень корн- ем;день дн- ём;модуль модул- ем;указатель указател- ем;переключатель переключател- ем;пользователь пользовател- ем;профиль профил- ем;язык;порт;сбой сбо-;слой сло-;псевдоним;ярлык;итог;конец конц-;хост;цикл;экран;срез;суффикс;префикс`,(w,stem,ins)=>{
   const s=stem?stem.replace('-',''):w
   const soft=/[ьй]$/.test(w)
   const y=/ий$/.test(w)
   return [s+(w==='путь'?'и':soft?'я':'а'),s+(w==='путь'?'и':soft?'ю':'у'),w,s+(ins||(soft?'ем':'ом')),s+(w==='путь'||y?'и':'е')]}),
  she:table(`база;библиотека;буква;версия;вершина;вкладка;высота;группа;дата;диагональ;дисперсия;длина;единица;задача;запись;иллюстрация;инструкция;истина;картинка;клавиша;кнопка;команда;константа;копия;ложь;линия;матрица;метка;минута;навигация;настройка;норма;область;обратная;операция;отладка;ошибка;память;папка;пара;подготовка;подпись;подписка;позиция;половина;полоса;пометка;последовательность;проверка;программа;процедура;публикация;работа;рамка;роль;связь;секунда;система;ссылка;статистика;статья;степень;страница;строка;сумма;схема;таблица;точка;фигура;форма;формула;функция;цитата;часть;шкала;ширина;ячейка;бесконечность;возможность;папка;ось;панель;переменная;черта;противоположность;принадлежность;очередь;ветка;служба;среда;область;кодировка;единица;маска;сборка;сторона;заливка;легенда;кривая;вероятность;модель;выборка`,w=>{
   if(/ь$/.test(w)){const s=w==='ложь'?'лж':w.slice(0,-1);return [s+'и',s+'и',w,(w==='ложь'?'лож':s)+'ью',s+'и']}
   if(/ая$/.test(w)){const s=w.slice(0,-2);return [s+'ой',s+'ой',s+'ую',s+'ой',s+'ой']}
   const s=w.slice(0,-1)
   if(/ия$/.test(w))return [s+'и',s+'и',s+'ю',s+'ей',s+'и']
   if(/я$/.test(w))return [s+'и',s+'е',s+'ю',s+'ей',s+'е']
   return [s+(/[кгхжшчщ]$/.test(s)?'и':'ы'),s+'е',s+'у',s+(/[жшчщц]$/.test(s)?'ей':'ой'),s+'е']}),
  it:table(`значение;условие;сообщение;изображение;описание;соединение;расширение;представление;предупреждение;объединение;окружение;объяснение;определение;отклонение;перемещение;подключение;преобразование;произведение;распределение;сокращение;событие;совпадение;измерение;изменение;исключение;деление;ожидание;открытие;обращение;количество;множество;место;поле;окно;слово;число;свойство;имя;время;задание;название;разделение;упрощение;возвращение;состояние;правило;указание;удаление;выражение;начало;право;качество`,w=>{
   if(/мя$/.test(w)){const s=w.slice(0,-1)+'ен';return [s+'и',s+'и',w,s+'ем',s+'и']}
   const s=w.slice(0,-1)
   return /о$/.test(w)?[s+'а',s+'у',w,s+'ом',s+'е']:[s+'я',s+'ю',w,s+'ем',s+(/ие$/.test(w)?'и':'е')]}),
  they:table(`адреса адресов;абзацы абзацев;атрибуты атрибутов;байты байтов;биты битов;блоки блоков;буквы букв;варианты вариантов;версии версий;границы границ;группы групп;единицы единиц;заголовки заголовков;записи записей;знаки знаков;значения значений;идентификаторы идентификаторов;изображения изображений;имена имён;категории категорий;клавиши клавиш;классы классов;ключи ключей;кнопки кнопок;команды команд;куски кусков;линии линий;места мест;метки меток;модули модулей;настройки настроек;номера номеров;нули нулей;области областей;объяснения объяснений;окна окон;ошибки ошибок;папки папок;параметры параметров;переносы переносов;подписи подписей;позиции позиций;поля полей;потоки потоков;правила правил;процессы процессов;пункты пунктов;размеры размеров;разности разностей;результаты результатов;рисунки рисунков;свойства свойств;символы символов;скобки скобок;сокращения сокращений;списки списков;ссылки ссылок;статьи статей;столбцы столбцов;страницы страниц;строки строк;суммы сумм;таблицы таблиц;термины терминов;файлы файлов;формы форм;фрагменты фрагментов;функции функций;цвета цветов;цитаты цитат;части частей;числа чисел;шаги шагов;элементы элементов;ячейки ячеек;события событий;аргументы аргументов;кавычки кавычек;службы служб;теги тегов;точки точек;слова слов;пробелы пробелов;пары пар;данные данных`,(w,gen)=>{
   if(w==='данные')return ['данных','данным',w,'данными','данных']
   const s=w.slice(0,-1),soft=/я$/.test(w)||/и$/.test(w)&&!/[кгхжшчщ]и$/.test(w)
   return [gen,s+(soft?'ям':'ам'),w,s+(soft?'ями':'ами'),s+(soft?'ях':'ах')]}),
  fixed:table(`всё всего всему всё всем всём;все всех всем все всеми всех;то того тому то тем том;этот этого этому этот этим этом;эта этой этой эту этой этой;это этого этому это этим этом;эти этих этим эти этими этих;тот того тому тот тем том;та той той ту той той;те тех тем те теми тех;один одного одному один одним одном;одна одной одной одну одной одной;одно одного одному одно одним одном;два двух двум два двумя двух;две двух двум две двумя двух;оба обоих обоим оба обоими обоих;обе обеих обеим обе обеими обеих;весь всего всему весь всем всём;вся всей всей всю всей всей;ничего ничего ничему ничего ничем ничём;самое самого самому самое самым самом;содержимое содержимого содержимому содержимое содержимым содержимом;что-то чего-то чему-то что-то чем-то чём-то;сам самого самому сам самим самом;сама самой самой саму самой самой;само самого самому само самим самом`,(w,...f)=>f),
  adjective(w){
   const s=w.slice(0,-2),e=w.slice(-2),hard=/[кгх]$/.test(s),hiss=/[жшчщ]$/.test(s)
   if(e==='ый'||e==='ой')return [s+'ого',s+'ому',w,s+(e==='ой'&&hard||hiss?'им':'ым'),s+'ом']
   if(e==='ий')return hard?[s+'ого',s+'ому',w,s+'им',s+'ом']:[s+'его',s+'ему',w,s+'им',s+'ем']
   if(e==='ая')return hiss?[s+'ей',s+'ей',s+'ую',s+'ей',s+'ей']:[s+'ой',s+'ой',s+'ую',s+'ой',s+'ой']
   if(e==='яя')return [s+'ей',s+'ей',s+'юю',s+'ей',s+'ей']
   if(e==='ое')return [s+'ого',s+'ому',w,s+(hard?'им':'ым'),s+'ом']
   if(e==='ее')return [s+'его',s+'ему',w,s+'им',s+'ем']
   if(e==='ые')return [s+'ых',s+'ым',w,s+'ыми',s+'ых']
   if(e==='ие')return [s+'их',s+'им',w,s+'ими',s+'их']
   return null}
 }
 const RUadj=/^(?:\p{Ll}+-)?\p{Ll}+(?:ый|ий|ой|ая|яя|ое|ее|ые|ие)$/u
 const RUpart=/(?:анн|енн|ённ|ящ|ющ|ущ|ащ|вш|нут|ят|ыт|им|ем)(ый|ий|ая|яя|ое|ее|ые|ие)$/u

 const PL={
  he:table(`adres adresu adresie;akapit akapitu akapicie;artykuł artykułu artykule;atrybut atrybutu atrybucie;bajt bajtu bajcie;bit bitu bicie;blok bloku bloku;błąd błędu błędzie;brak braku braku;certyfikat certyfikatu certyfikacie;ciąg ciągu ciągu;cosinus cosinusa cosinusie;cytat cytatu cytacie;czas czasu czasie;czasomierz czasomierza czasomierzu;dzień dnia dniu;dźwięk dźwięku dźwięku;element elementu elemencie;film filmu filmie;folder folderu folderze;formularz formularza formularzu;fragment fragmentu fragmencie;identyfikator identyfikatora identyfikatorze;iloczyn iloczynu iloczynie;indeks indeksu indeksie;język języka języku;kanał kanału kanale;kawałek kawałka kawałku;klawisz klawisza klawiszu;klucz klucza kluczu;kod kodu kodzie;kolor koloru kolorze;komunikat komunikatu komunikacie;kontekst kontekstu kontekście;koniec końca końcu;kursor kursora kursorze;kąt kąta kącie;licznik licznika liczniku;link linku linku;logarytm logarytmu logarytmie;miesiąc miesiąca miesiącu;moduł modułu module;nagłówek nagłówka nagłówku;numer numeru numerze;obiekt obiektu obiekcie;obraz obrazu obrazie;obszar obszaru obszarze;odstęp odstępu odstępie;odtwarzacz odtwarzacza odtwarzaczu;operator operatora operatorze;opis opisu opisie;pakiet pakietu pakiecie;parametr parametru parametrze;pasek paska pasku;pierwiastek pierwiastka pierwiastku;plik pliku pliku;podpis podpisu podpisie;podział podziału podziale;pośrednik pośrednika pośredniku;powrót powrotu powrocie;port portu porcie;początek początku początku;profil profilu profilu;program programu programie;przełącznik przełącznika przełączniku;przycisk przycisku przycisku;przypadek przypadku przypadku;punkt punktu punkcie;rekord rekordu rekordzie;rodzaj rodzaju rodzaju;rok roku roku;rozmiar rozmiaru rozmiarze;rysunek rysunku rysunku;schemat schematu schemacie;sekret sekretu sekrecie;sinus sinusa sinusie;skrót skrótu skrócie;slot slotu slocie;strumień strumienia strumieniu;suwak suwaka suwaku;sygnał sygnału sygnale;symbol symbolu symbolu;system systemu systemie;tangens tangensa tangensie;tekst tekstu tekście;test testu teście;token tokenu tokenie;typ typu typie;tytuł tytułu tytule;uchwyt uchwytu uchwycie;użytkownik użytkownika użytkowniku;wariant wariantu wariancie;widok widoku widoku;wiersz wiersza wierszu;wpis wpisu wpisie;wskaźnik wskaźnika wskaźniku;wybór wyboru wyborze;wykres wykresu wykresie;wymiar wymiaru wymiarze;wynik wyniku wyniku;wyzwalacz wyzwalacza wyzwalaczu;wzorzec wzorca wzorcu;wzór wzoru wzorze;wątek wątku wątku;zakres zakresu zakresie;zbiór zbioru zbiorze;znacznik znacznika znaczniku;znak znaku znaku;format formatu formacie;proces procesu procesie;prostokąt prostokąta prostokącie;katalog katalogu katalogu;łańcuch łańcucha łańcuchu;odcień odcienia odcieniu`,(w,gen,loc)=>{
   const s=gen.slice(0,-1);return [gen,s+'owi',w,(/i$/.test(s)?s:/[kg]$/.test(s)?s+'i':s)+'em',loc]}),
  she:table(`baza bazie;biblioteka bibliotece;data dacie;etykieta etykiecie;funkcja funkcji;godzina godzinie;grupa grupie;ilustracja ilustracji;instrukcja instrukcji;karta karcie;klasa klasie;kolejność kolejności;kolumna kolumnie;komórka komórce;kontrola kontroli;konwersja konwersji;kopia kopii;kwota kwocie;liczba liczbie;linia linii;lista liście;macierz macierzy;metoda metodzie;minuta minucie;nawigacja nawigacji;nazwa nazwie;norma normie;odpowiedź odpowiedzi;odwrotność odwrotności;opcja opcji;operacja operacji;pamięć pamięci;para parze;potęga potędze;pozycja pozycji;praca pracy;prawda prawdzie;procedura procedurze;przekątna przekątnej;publikacja publikacji;ramka ramce;reguła regule;reszta reszcie;rola roli;sekcja sekcji;sekunda sekundzie;sesja sesji;spacja spacji;stała stałej;strona stronie;suma sumie;tabela tabeli;tablica tablicy;treść treści;wariancja wariancji;wartość wartości;warstwa warstwie;wersja wersji;właściwość właściwości;zawartość zawartości;zmiana zmianie;zmienna zmiennej;ścieżka ścieżce;średnia średniej;część części;połowa połowie;długość długości;szerokość szerokości;wysokość wysokości;różnica różnicy;nieskończoność nieskończoności;usługa usłudze;kolejka kolejce;gałąź gałęzi;ikona ikonie;wiadomość wiadomości;maska masce;subskrypcja subskrypcji`,(w,loc)=>{
   if(!/a$/.test(w))return [loc,loc,w,loc.replace(/y$/,'')+(/[y]$/.test(loc)?'ą':'ą'),loc]
   const s=w.slice(0,-1)
   if(/ej$/.test(loc))return [loc,loc,s+'ą',s+'ą',loc]
   const gen=/[jl]$/.test(s)?s+'i':/i$/.test(s)?s+(/[pnbm]i$/.test(s)&&w!=='linia'?'i':'i'):/[kg]$/.test(s)?s+'i':s+'y'
   return [w==='kopia'?'kopii':w==='linia'?'linii':gen,loc,s+'ę',s+'ą',loc]}),
  it:table(`pole polu;okno oknie;miejsce miejscu;źródło źródle;środowisko środowisku;słowo słowie;polecenie;odwołanie;ustawienie;wywołanie;zadanie;zapytanie;zdarzenie;znaczenie;żądanie;wyjście;wejście;wyjaśnienie;pojęcie;połączenie;powodzenie;ostrzeżenie;opóźnienie;odchylenie;niepowodzenie;przeciwieństwo przeciwieństwie;przygotowanie;przeniesienie;rozszerzenie;sprawdzenie;dzielenie;łączenie;otwarcie;dopasowanie;zaznaczenie;zdanie;działanie;imię;urządzenie;zabezpieczenie;zdjęcie;prawo prawie;powtórzenie;przypisanie;hasło haśle`,(w,loc)=>{
   const s=w.slice(0,-1);if(w==='imię')return ['imienia','imieniu',w,'imieniem','imieniu']
   return [s+'a',s+'u',w,(/[kg]$/.test(s)?s+'i':s)+'em',loc||s+'u']}),
  they:table(`adresy adresów;akapity akapitów;artykuły artykułów;atrybuty atrybutów;bajty bajtów;bity bitów;bloki bloków;cudzysłowy cudzysłowów;cytaty cytatów;części części;etykiety etykiet;foldery folderów;formularze formularzy;fragmenty fragmentów;funkcje funkcji;grupy grup;identyfikatory identyfikatorów;ilustracje ilustracji;instrukcje instrukcji;kategorie kategorii;kawałki kawałków;klasy klas;klawisze klawiszy;klucze kluczy;kolumny kolumn;komórki komórek;kroki kroków;liczby liczb;linie linii;linki linków;listy list;miejsca miejsc;nagłówki nagłówków;napisy napisów;nazwy nazw;obrazy obrazów;obszary obszarów;odtwarzacze odtwarzaczy;okna okien;opcje opcji;operacje operacji;pary par;pliki plików;podpisy podpisów;podziały podziałów;pojęcia pojęć;pola pól;pozycje pozycji;przyciski przycisków;rysunki rysunków;różnice różnic;sekundy sekund;spacje spacji;skróty skrótów;statystyki statystyk;sumy sum;tabele tabel;tytuły tytułów;usługi usług;ustawienia ustawień;wartości wartości;wiersze wierszy;wpisy wpisów;wyjaśnienia wyjaśnień;wyniki wyników;właściwości właściwości;zera zer;znaczniki znaczników;znaki znaków;elementy elementów;parametry parametrów;strony stron;znaczenia znaczeń;zdarzenia zdarzeń;błędy błędów;słowa słów;zmienne zmiennych;zmiany zmian;moduły modułów;procesy procesów;punkty punktów;kolory kolorów;reguły reguł;teksty tekstów;wątki wątków;zadania zadań;dane danych`,(w,gen)=>{
   if(w==='dane')return ['danych','danym',w,'danymi','danych']
   if(w==='zmienne')return ['zmiennych','zmiennym',w,'zmiennymi','zmiennych']
   const s=/[^kg]i$/.test(w)?w:/ie$/.test(w)&&/[nr]ie$/.test(w)?w.slice(0,-1):w.slice(0,-1);return [gen,s+'om',w,s+'ami',s+'ach']}),
  fixed:table(`wszystko wszystkiego wszystkiemu wszystko wszystkim wszystkim;wszystkie wszystkich wszystkim wszystkie wszystkimi wszystkich;to tego temu to tym tym;ten tego temu ten tym tym;ta tej tej tę tą tej;te tych tym te tymi tych;jeden jednego jednemu jeden jednym jednym;jedna jednej jednej jedną jedną jednej;jedno jednego jednemu jedno jednym jednym;dwa dwóch dwóm dwa dwoma dwóch;dwie dwóch dwóm dwie dwiema dwóch;oba obu obu oba oboma obu;obie obu obu obie obiema obu;coś czegoś czemuś coś czymś czymś;cokolwiek czegokolwiek czemukolwiek cokolwiek czymkolwiek czymkolwiek;nic niczego niczemu nic niczym niczym;co czego czemu co czym czym`,(w,...f)=>f),
  adjective(w,many){
   const e=w.slice(-1),s=w.slice(0,-1)
   if(e==='y')return [s+'ego',s+'emu',w,s+'ym',s+'ym']
   if(e==='i')return [w+'ego',w+'emu',w,w+'m',w+'m']
   if(e==='a')return [s+(/[kg]$/.test(s)?'iej':'ej'),s+(/[kg]$/.test(s)?'iej':'ej'),s+'ą',s+'ą',s+(/[kg]$/.test(s)?'iej':'ej')]
   if(e==='e'){const soft=/i$/.test(s),b=soft?s:s+'y';return many?[b+'ch',b+'m',w,b+'mi',b+'ch']:[w+'go',w+'mu',w,b+'m',b+'m']}
   return null}
 }
 const PLadj=/^\p{Ll}+(?:y|i|a|e)$/u
 const PLpart=/(?:ąc|ęt|yt|ut|it|art|ow|n)(y|a|e)$/u
 const PLnot=list(`lub albo dla gdy gdzie przy po na za od do bez co czy nie tylko ma jeśli niech liczba lista funkcja`)
 const gender=(lang,w)=>/(?:ый|ий|ой|y|i)$/.test(w)?'he':/(?:ая|яя|a)$/.test(w)?'she':/(?:ое|ее)$/.test(w)?'it':/(?:ые|ие)$/.test(w)?'they':'e'
 function slavic(lang,cell,form){
  const at=ORDER.indexOf(form),L=lang==='ru'?RU:PL,adj=lang==='ru'?RUadj:PLadj,part=lang==='ru'?RUpart:PLpart
  if(at<0)return cell
  const bits=cell.match(/^(\{\d\}-)(\p{Ll}.*)$/su)
  if(bits)return bits[1]+slavic(lang,bits[2],form)
  const words=cell.split(/([ ,;:()]+)/)
  // "x równe 5", "x, преобразованное в число": the word about it takes the ending, the name stays.
  const equal=cell.match(/^(\{\d\},? )(równe|\p{Ll}{4,}(?:[нт]ное|нное|тое)|равное)(?= )/u)
  if(equal)return equal[1]+L.adjective(equal[2],false)[at]+cell.slice(equal[0].length)
  if(!/^\p{Ll}/u.test(words[0]))return cell
  const noun=w=>{for(const k of ['he','she','it','they'])if(L[k].has(w))return k;return null}
  // Adjectives, then the noun. "nowy {0}": the adjective alone, the name stays.
  let k=0,kind=null
  while(k<words.length){
   const w=words[k]
   kind=noun(w)
   if(kind)break
   if(w==='содержимое'){k+=2;break}
   if(L.fixed.has(w)||adj.test(w)&&!PLnot.has(w)){if(words[k+1]!==' ')  {k+=2;break}k+=2;continue}
   break
  }
  if(!kind&&!k)return cell
  const many=kind==='they'
  for(let i=0;i<k&&i<words.length;i+=2){
   const w=words[i]
   if(L.fixed.has(w))words[i]=L.fixed.get(w)[at]
   else if(adj.test(w)){const f=L.adjective(w,many);if(!f)return cell;words[i]=f[at]}
   // "все", "to" and the like stand alone or before the noun
  }
  if(kind){
   words[k]=L[kind].get(words[k])[at]
   // "data i godzina": both nouns.
   if(/^(?:i|oraz|lub|albo|и|или)$/.test(words[k+2])&&/^\p{Ll}/u.test(words[k+4]||''))return words.slice(0,k+4).join('')+slavic(lang,words.slice(k+4).join(''),form)
   // What is said about the noun afterwards agrees with it: "wartość zapisana pod {0}", "значение, полученное из {0}".
   for(let i=k+2;i<words.length;i+=2){
    const w=words[i]
    if(noun(w)||/^\{/.test(w)&&!/^\{\d\}$/.test(w))continue
    const m=w.match(part)
    if(!m||!adj.test(w)||w.length<4||PLnot.has(w))continue
    const g=gender(lang,w),fits=lang==='ru'?g===kind:g===kind||g==='e'&&(kind==='it'||kind==='they')
    if(!fits)continue
    const f=L.adjective(w,many);if(f)words[i]=f[at]
   }
  }
  return words.join('')
 }
 const VERB={
  ru:/^(?:(?!(?:есть|пусть|почти|путь|часть|память|\p{L}*(?:ост[ьи]|асть|асти|мяти|сет[ьи]))$)\p{L}+(?:ть|ти|чь|ться|тись)|содержит|принимает|хранит|имеет|возвращает|даёт|задаёт|предлагает|получает|обрабатывает|находит|открывает|меняет|создаёт|включает|означает|используя|удерживая|передав|выдав|заполняя|через|про|вызывает|читает|проверяет|запускает|требуя|вызовут|вызывают|выдадут|поймать|перехватывает|выводит|показывает|записывает|добавляет|удаляет|закрывает|использует|обозначает|означая|добавляя|оставляя|пропуская|заменяя|сохраняя|закрывая|повторяет|сообщает|удерживает|разбивает|группирует|распределяет|считает|суммирует|ищет|предоставляет|передаёт|присваивая|вычислив|получив|задав|вернув|показав|передавая|указав|отправляя|читая|дают|делает|выбирает|делят|напишет|вызовет|включая|добавит|заменит|знают|несёт)$/iu,
  pl:/^(?:ustaw|uruchom|zapisz|wywołaj|skopiuj|otwórz|dodaj|wypisz|zwróć|usuń|przekaż|wczytaj|wstaw|weź|pokaż|oznacz|przesuń|podziel|zachowaj|zdefiniuj|zadeklaruj|utwórz|zgłoś|pobierz|posortuj|oblicz|wypełnij|zmień|połóż|porównaj|narysuj|umieść|udostępnij|zainicjuj|pozostaw|zablokuj|wyślij|trzymaj|włącz|wyłącz|przygotuj|zapamiętaj|zwolnij|zamknij|pomiń|sprawdź|zamień|odczytaj|dołącz|zastąp|wykonaj|przenieś|odejmij|pomnóż|zaokrąglij|zwiększ|zmniejsz|ukryj|odwiedź|traktuj|zawiera|przyjmuje|zwraca|przechowuje|daje|oferuje|ma|otrzymuje|wyszukuje|zmienia|podaje|tworzy|otwiera|obsługuje|przez|zwracając|podając|przekazując|wypełniając|dając|zgłoszą|zgłasza|wywołuje|sprawdza|zapisuje|dodaje|usuwa|zamyka|oznacza|dodając|zostawiając|pomijając|zamieniając|zachowując|zamykając|pokazuje|wypisuje|czyta|odczytuje|grupuje|przydziela|utrzymuje|dają|wyszukaj|uruchamiaj|przechowuj|porównuj|przeszukaj|spakuj|przetwórz|opróżnij|odbierz|zdejmij|powiadom|odblokuj|przywróć|czytać|zmieniać|zapisać|uruchamiać|ogłosić|narysować|zastąpić|pokazywać|wywoływać|odczytywać|mieć|mają|znają|rozłóż|odrzuć|dopisz|wyzeruj|zarezerwuj|wyznacz|wydaj|zastosuj|współdzielą|spełnia|spełniają|spełniać|osiągnie|uruchamia|kopiuje|ładuje|przyjmij|sumuje|liczy|zanotuj|niech)$/iu
 }
 const OF={
  ru:/^(?:больше|меньше|новее|старше|раньше|позже|выше|относительно|достигло|достигнет|более|менее|требует|касается|вокруг|внутри|вне|около|кроме|вместо|после|без|среди|подстановкой|помощью|из|от|до|у|для|ниже|выше|против|из-за|начиная|значение|длины|вызова|объекта|копия|копию|часть|конец|начало|содержимое)$/iu,
  pl:/^(?:do|od|dla|bez|u|obok|według|podczas|oprócz|wśród|spośród|wewnątrz|około|powyżej|poniżej|zamiast|względem|użyj|używa|używaj|używać|używają|używając|wymaga|dotyczy|szukaj|obiektu|wywołania|wyniku|elementów|wokół|kopia|kopię|część|koniec|początek|zawartość|podstawie|pomocą|użyciem)$/iu
 }
 function needSlavic(lang,cell,key,before,i){
  const w=last(before),e=english(key,i)
  // "what this gives": the phrase is the one that gives.
  if(/(?:co|что) (?:daje|zwraca|wypisuje|robi|даёт|возвращает|выводит|делает) \(?$/.test(before))return ''
  if(/(?:вызвать|выдать|zgłoś|zgłosić): $/.test(before))return 'acc'
  if(!before||/[:„“"—]\s*$/.test(before))return ''
  if(lang==='ru'){
   if(w==='значение'&&/рисвоить/.test(before))return 'acc'
   if(/^равн(?:о|а|ы|ое|ого|ому|ым|ом|ой|ую|ые|ых|ыми|ен)$/.test(w))return 'dat'
   if(w==='в'||w==='на'||w==='во')return /^(?:into|onto|to|for|by|times)$/.test(e)||/(?:множить|елить|елится|амен\p{L}+|указывает|ссылается|похож\p{L}*|величить|меньшить|двинуть|влияет|превра\p{L}+|образ\p{L}+) (?:[^,:;]* )?(?:на|в) \(?$/u.test(before)?'acc':'loc'
   if(w==='с'||w==='со')return /^(?:from|starting|since|at)$/.test(e)?'gen':'ins'
   if(/^(?:к|ко|по|присвоить|соответствует|согласно|благодаря)$/.test(w))return 'dat'
   if(/^(?:под|над|между|перед|за|является|управляет|служит|становится|становятся|станет|стать)$/.test(w))return 'ins'
   if(/^(?:о|об|при)$/.test(w))return 'loc'
  }else{
   if(w==='w'||w==='we')return /(?:amie[nń]\p{L}*|kształc\p{L}*|konwert\p{L}*) (?:\{\d\} )?we? \(?$/iu.test(before)?'acc':'loc'
   if(w==='na')return /^(?:to|into|onto|for|until|by)$/.test(e)||/(?:amie[nń]\p{L}*|odziel|wskazuje|ustaw\p{L}*|podobn\p{L}*|wpływa|czeka\p{L}*) (?:[^,:;]* )?na \(?$/iu.test(before)?'acc':'loc'
   if(w==='z'||w==='ze')return /^(?:with|using|and|by)$/.test(e)?'ins':'gen'
   if(w==='o')return /^(?:by)$/.test(e)?'acc':''
   if(/^(?:pod|nad|między|przed|za|jest\s*rodzajem|rodzajem)$/.test(w))return 'ins'
   if(/^(?:równe|równy|równa|równym|równej|równego|odpowiada|przypisz|przeciwko|dzięki)$/.test(w))return 'dat'
   if(/^(?:po|przy)$/.test(w))return 'loc'
  }
  if(/ staje się $/.test(before))return 'ins'
  if(OF[lang].test(w)||(lang==='ru'?/(?:ания|ения|ития|ытия)$/:/(?:ania|enia|ęcia)$/).test(w))return 'gen'
  if(/^(?:удовлетворяющ|соответствующ|odpowiadając)/.test(w))return 'dat'
  if(VERB[lang].test(w)||/(?:ąc(?:y|a|e|ych|ą|ego|ej|ym|ymi)?|[юяуа]щ(?:ий|ая|ее|ие|их|им|ими|его|ей|ую|ем))$/.test(w))return 'acc'
  if(e==='of'&&!/^(?:и|или|i|lub|oraz)$/.test(w))return 'gen'
  return ''
 }

 // ---- All languages with cases or clauses: where a slot simply continues the one before it, it takes the same form.
 const cache=new Map()
 function shape(lang,key,cell,form=''){
  if(lang!=='de'&&lang!=='pl'&&lang!=='ru')return {text:cell,forms:[]}
  const id=lang+form+'|'+key+'|'+cell
  let found=cache.get(id)
  if(!found){
   const text=!form?cell:lang==='de'?german(cell,form):slavic(lang,cell,form)
   const forms=[]
   let end=0,first=true
   // Read off the wording as written: the verb that has moved to the end still says "den Text".
   for(const m of cell.matchAll(SLOT)){
    const before=cell.slice(0,m.index),gap=cell.slice(end,m.index)
    const need=lang==='de'?needGerman(cell,key,before,m[1]):needSlavic(lang,cell,key,before,m[1])
    if(first&&/^(?:nicht )?\(?$/.test(before)&&(form!=='sub'||text===cell))forms.push(form||need)
    else if(!first&&/^,? ?(?:und|oder|i|lub|oraz|albo|a|и|или|,|, dann|, potem|, затем) $|^, $/.test(gap))forms.push(forms[forms.length-1])
    else if(!first&&/^\(?\{/.test(cell)&&/^ (?:jako|как) \(?$/.test(gap))forms.push(forms[0])
    else forms.push(need==='sub'&&lang!=='de'?'':need)
    first=false
    end=m.index+m[0].length
   }
   found={text,forms}
   if(cache.size>20000)cache.clear()
   cache.set(id,found)
  }
  return found
 }

 // ---- Words that agree with what they are said about: "la longueur est nulle", "длина равна", "tekst zakończony"
 const HEAD={
  fr:t=>{let m=t.match(/^(?:les|des|ces|(?:tous|toutes) les|\d+) (?:deux |trois |premi\p{L}+ |derni\p{L}+ )?(\p{L}+)/u);if(m)return /^(?:valeurs|données|lignes|colonnes|entrées|clés|parties|lettres|étapes|cellules|pages|différences|racines|erreurs|fonctions|listes|images|adresses|options|tables|positions|sommes|moyennes|puissances|classes|propriétés|commandes|variables|dates|heures|marques|touches|couleurs|paires|chaînes|sorties|réponses|requêtes|instructions|bornes|tailles|longueurs|notes|informations|balises)$/.test(m[1])?'fs':'ms'
   return /^(?:la|une|cette|aucune) /.test(t)||/^(?:l’|cette |chaque )(?:entrée|adresse|erreur|heure|instruction|étape|image|exception|aire|opération|option|expression|extension|étiquette|épaisseur|union|unité|écriture|ancienne|intersection|liste|valeur|ligne|clé|date|partie)/.test(t)?'f':'m'},
  es:t=>/^(?:los|unos|estos|todos los|\d+) /.test(t)?'ms':/^(?:las|unas|estas|todas las) /.test(t)?'fs':/^(?:la|una|esta|ninguna|toda la) /.test(t)?'f':'m',
  'pt-BR':t=>/^(?:os|uns|estes|todos os|\d+) /.test(t)?'ms':/^(?:as|umas|estas|todas as) /.test(t)?'fs':/^(?:a|uma|esta|nenhuma|toda a) /.test(t)?'f':'m',
  it:t=>/^(?:i|gli|questi|tutti (?:i|gli)|\d+) /.test(t)?'ms':/^(?:le|queste|tutte le) /.test(t)?'fs':/^(?:la|una|questa|nessuna|tutta la) /.test(t)||/^un’/.test(t)||/^l’(?:entrata|etichetta|ora|immagine|istruzione|operazione|eccezione|unione|ultima|impostazione|estensione|azione|età|opzione|altezza|area|espressione|intestazione|uscita|altra)/.test(t)?'f':'m'
 }
 const tail3=(w,f,ms,fs,g)=>g==='f'?w+f:g==='ms'?w+ms:w+fs
 const BEND={
  fr:(w,g)=>/^faux$/.test(w)?({f:'fausse',ms:'faux',fs:'fausses'})[g]:/^nul$/.test(w)?({f:'nulle',ms:'nuls',fs:'nulles'})[g]:/^égal$/.test(w)?({f:'égale',ms:'égaux',fs:'égales'})[g]:/if$/.test(w)?tail3(w.slice(0,-1),'ve','fs','ves',g):/[xs]$/.test(w)?({f:w+'e',ms:w,fs:w+'es'})[g]:/e$/.test(w)?(g==='f'?w:w+'s'):tail3(w,'e','s','es',g),
  es:(w,g)=>/o$/.test(w)?tail3(w.slice(0,-1),'a','os','as',g):g==='f'?w:w+'es',
  'pt-BR':(w,g)=>/o$/.test(w)?tail3(w.slice(0,-1),'a','os','as',g):g==='f'?w:/l$/.test(w)?w.slice(0,-1)+'is':/r$/.test(w)?w+'es':w+'s',
  it:(w,g)=>/o$/.test(w)?tail3(w.slice(0,-1),'a','i','e',g):g==='f'?w:w.slice(0,-1)+'i'
 }
 const SAID={
  fr:/^(?:(?!(?:ou|qui|si|ici|ainsi|aussi|jusqu|lui|mais|depuis|celui|ni|et|puis|fois|vis|suivi)$)\p{L}+(?:é|i|u|it|is|ert)|négatif|positif|vrai|faux|nul|égal|supérieur|inférieur|vide|différent|prêt|absent|présent|valide)$/u,
  es:/^(?:\p{L}+(?:ado|ido|ído)|escrito|abierto|puesto|visto|descrito|vacío|negativo|positivo|falso|verdadero|igual|mayor|menor|distinto|listo|válido)$/u,
  'pt-BR':/^(?:\p{L}+(?:ado|ido|ído)|escrito|aberto|feito|visto|posto|descrito|vazio|negativo|positivo|falso|verdadeiro|igual|maior|menor|diferente|pronto|válido|inválido)$/u,
  it:/^(?:\p{L}+(?:ato|uto|ito)|scritto|letto|messo|diviso|preso|esteso|reso|aperto|visto|fatto|chiuso|vuoto|negativo|positivo|falso|vero|uguale|maggiore|minore|diverso|pronto|valido)$/u
 }
 const IS={fr:{est:'sont','n’est':'ne sont',a:'ont'},es:{es:'son',está:'están',tiene:'tienen'},'pt-BR':{é:'são',está:'estão',for:'forem'},it:{è:'sono',ha:'hanno'}}
 const BETWEEN=/^(?:est|n’est|pas|plus|jamais|ni|ou|et|non|no|não|es|está|é|è|for|y|o|e|ou|muy|a|doit|être|debe|ser|deve|essere)$/
 const RUSHORT=list(`равно пусто задано известно отрицательно положительно истинно ложно заполнено верно неверно доступно чётно нечётно найдено определено защищено создано выбрано скрыто загружено включено выключено помечено записано сделано бесконечно изменено установлено открыто закрыто`)
 const RUMASC={равно:'равен',отрицательно:'отрицателен',положительно:'положителен',истинно:'истинен',ложно:'ложен',верно:'верен',неверно:'неверен',доступно:'доступен',чётно:'чётен',нечётно:'нечётен',бесконечно:'бесконечен'}
 const PLSAID=/^(?:\p{Ll}{2,}(?:one|ane|ęte|yte|ite|rte|ące)|równe|różne|puste|mniejsze|większe|ujemne|dodatnie|znane|fałszywe|parzyste|nieparzyste|dostępne|gotowe|widoczne|niepoprawne|nieskończone|nowsze|starsze)$/u
 const kinds={}
 // he, she, it or they: the noun a Russian or Polish phrase is about, in the form it stands in.
 function kindOf(lang,text,form){
  const L=lang==='ru'?RU:PL,at=ORDER.indexOf(form),id=lang+at
  if(!kinds[id]){kinds[id]=new Map();for(const k of ['they','it','she','he'])for(const [w,f] of L[k])kinds[id].set(at<0?w:f[at],k)}
  if(/^\(*(?:текущ(?:ие|их|им|ими) дат|(?:bieżąca |aktualna )?data i godzina)/.test(text))return 'they'
  for(const w of text.replace(/^\(+/,'').split(/[ ,;:()]+/,5)){
   if(kinds[id].has(w))return kinds[id].get(w)
   if(!/^(?:\d+-)?\p{Ll}+$/u.test(w)||w.length<3)return null
  }
  return null
 }
 function bend(lang,word,kind,form){
  if(kind==='it'||!kind)return word
  const at=ORDER.indexOf(form),L=lang==='ru'?RU:PL
  if(lang==='ru'){
   if(RUSHORT.has(word))return kind==='he'?RUMASC[word]||word.slice(0,-1).replace(/нн$/,'н'):word.slice(0,-1)+(kind==='she'?'а':'ы')
   const m=word.match(/^(\p{Ll}{3,}(?:нн|т|щ|вш|ем|им|ш|н|ск))(ое|ее|ого|его|ому|ему|ым|им|ом|ем)$/u)
   if(!m)return word
   const whole=kind==='he'?m[1]+(/[жшщчкгх]$/.test(m[1])?'ий':'ый'):kind==='she'?m[1]+'ая':m[1]+(/[жшщчкгх]$/.test(m[1])?'ие':'ые')
   return at<0?whole:L.adjective(whole,kind==='they')?.[at]||word
  }
  const m=word.match(/^(\p{Ll}+?)(e|ego|emu|ym|im)$/u)
  if(!m)return word
  const whole=m[1]+(kind==='he'?'y':kind==='she'?'a':'e')
  return at<0?whole:L.adjective(whole,kind==='they')?.[at]||word
 }
 // What stands before the slot tells whether the words after it are about the slot: "Si {0} est nul", "{0} converti en".
 const ABOUT=/^(?:\(|(?:.* )?(?:si|que|où|dont|tant que|se|che|finché|mientras|enquanto|quando|cuando|quand|et|ou|y|o|e|если|пока|что|где|когда|и|или|jeśli|że|czy|gdy|dopóki|gdzie|i|lub) \(?)?$/iu
 function agree(lang,before,part,form,next){
  if(part.start||!ABOUT.test(before)||!/^,? \p{Ll}/u.test(next))return next
  const roman=HEAD[lang],bare=part.text.replace(/^\(+/,'')
  if(!roman&&lang!=='ru'&&lang!=='pl')return next
  const g=roman?(/^(?:la|a) \p{L}+ (?:y|e|et) (?:la |a |l’)?\p{L}+ (?:actuales|atuais|actuelles|attuali)/u.test(bare)?'fs':roman(bare)):kindOf(lang,part.text,form)
  if(!g||g==='m'||g==='it')return next
  const words=next.split(/( |, )/)
  for(let i=0;i<words.length;i++){
   const w=words[i]
   if(!w||w===' '||w===', ')continue
   if(roman){
    if(/s$/.test(g)&&IS[lang][w]){words[i]=IS[lang][w];continue}
    if(IS[lang][w]||BETWEEN.test(w))continue
    if(!SAID[lang].test(w))break
    words[i]=BEND[lang](w,g)
   }else if(lang==='ru'){
    if(/^(?:не|или|и|ни|будет|было|должно|быть)$/.test(w))continue
    const now=bend(lang,w,g,form)
    if(now===w)break
    words[i]=now
   }else{
    if(w==='jest'){if(g==='they')words[i]='są';continue}
    if(/^(?:nie|lub|i|albo|być|musi)$/.test(w))continue
    if(!PLSAID.test(w))break
    words[i]=bend(lang,w,g,/jest $/.test(words.slice(0,i).join(''))?'':form)
   }
  }
  return words.join('')
 }

 // ---- Remarks that close with a comma before the sentence goes on: "ausgefüllt mit sum, ausgeben", "то, что …, равно 0"
 // Walks over the parts of a text that stand outside quotation marks and brackets.
 function outside(text,wanted){
  let depth=0,quoted=false
  const at=[]
  for(let i=0;i<text.length;i++){
   const c=text[i]
   if(c==='"'&&text[i-1]!=='\\')quoted=!quoted
   if(quoted)continue
   if('(（[“「'.includes(c))depth++
   else if(')）]”」'.includes(c))depth=Math.max(0,depth-1)
   else if(!depth&&text.startsWith(wanted,i))at.push(i)
  }
  return at
 }
 const REMARK={
  de:new RegExp('^(?:ausgefüllt|gelesen|geschrieben|geteilt|getrennt|verbunden|umgewandelt|angewandt|behandelt|geöffnet|gebildet|gerundet|sortiert|beginnend|unveränderlich|aufgerundet|abgerundet|gezählt|an (?:jedem|jeder)|zu (?:einer|einem) |falls|wenn|wobei|nur |für (?:jede|die )|unten |aus .* gebildet|was |wo |woher |solange|sofern|wie |ohne .* zu |von .* aus |(?:(?:in|an|auf|mit|zu|für|von|aus) )?(?:der|die|das|dem|den|deren|dessen) .*(?:'+[...FINITE].join('|')+'|en|t)$)','u'),
  ru:/^(?:что|чт|(?:(?:в|на|с|из|для|по|от|к) )?котор|если|только|для кажд|пока|где|когда|недопустим|упрощ|считая|начиная|не |а если|\p{Ll}+(?:нн|ющ|ящ|вш|щ|ем|им|ят|ыт|ут)(?:ый|ая|ое|ые|ого|ой|ому|ым|ую|ых|ыми|ом|ий|ее|ие|его|ей|ему|их|ими)(?= |$))/u,
  pl:/^(?:co|(?:(?:w|na|z|do|o|od) )?któr|jeśli|gdy|tylko|dla każd|dopóki|gdzie|skąd|kiedy|a jeśli|zaczynając|licząc)/u
 }
 const ROMAN=/^(?:leíd|abiert|simplificad|unid|mostrad|detallad|que |solo si|por cada|lid|abert|unido|só onde|para cada|listad|lu[es]?s? |ouvert|réuni|simplifié|montrée?|détaillé|pour chaque|seulement si|lett|apert|semplificat|unit|mostrat|elencat|per ogni|solo se|che )/u
 function closes(lang,part,next){
  if(part.raw||!/^ [\p{Ll}]/u.test(next))return false
  if(['es','pt-BR','fr','it'].includes(lang)&&!/^ (?:es|está|son|no|est|n’est|sont|vaut|è|non|é|não|são|contiene|contient|contém) /.test(next))return false
  const at=outside(part.text,', ').pop()
  if(at===undefined)return false
  return (REMARK[lang]||ROMAN).test(part.text.slice(at+2))
 }
 // A long explanation after a colon goes behind the verb: "names auf das, was herauskommt, setzen: cheap nehmen …"
 function behind(lang,out,part,tail){
  const verb=lang==='de'?/^,? \p{Ll}+(?:en|ern|eln)(?: \([^()]*\))?$/u:lang==='ja'?/^ ?[にをがでの][^:：]*$/u:null
  if(!verb||part.raw||!verb.test(tail))return null
  const at=outside(part.text,': ')[0]
  if(at===undefined||!/(?:dabei herauskommt|次から出てくるもの)$/.test(part.text.slice(0,at)))return null
  const start=out.length-part.text.length,head={...part,text:part.text.slice(0,at)}
  const comma=lang==='de'&&!tail.startsWith(',')&&closes(lang,head,tail)?',':''
  return out.slice(0,start)+head.text+comma+(lang==='ja'?tail.trim():tail)+part.text.slice(at)
 }
 // "the text" and then a description instead of the text itself goes in brackets: "el texto (la carpeta donde … y luego …)".
 // After a word that says what the text is, such as "folder" or "message", the brackets alone are enough.
 const TEXT={de:/(?:Text) $/,es:/(?:texto) $/,'pt-BR':/(?:texto) $/,fr:/(?:texte) $/,it:/(?:testo) $/,pl:/(?:[Tt]ekst(?:u|em|owi|cie)?) $/,ru:/(?:[Тт]екст(?:а|у|ом|е)?) $/,ja:/文字列 ?$/,'zh-CN':/文本 ?$/}
 const DESCRIBED={de:/^(?:der|die|das|den|dem|ein|eine|einen|einem) /,es:/^(?:el|la|los|las|un|una) /,'pt-BR':/^(?:o|a|os|as|um|uma) /,fr:/^(?:le |la |les |l’|un |une )/,it:/^(?:il |lo |la |i |gli |le |l’|un |una )/,pl:/^(?:\p{Ll}{3,} |folder, |plik, )/u,ru:/^[а-яё]{3,}[ ,]/,ja:/^[\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Han}]/u,'zh-CN':/^\p{Script=Han}/u}
 const CASE={de:/^Fall $/,es:/^caso $/i,'pt-BR':/^caso $/i,fr:/^cas $/i,it:/^caso $/i,pl:/^przypadek $/i,ru:/^случай $/i,'zh-CN':/^情况 ?$/}
 const NAMED={de:/(?:Ordner|Datei|Meldung|Warnung|Fehler)s? $/,es:/(?:carpeta|archivo|mensaje|error|advertencia) $/,'pt-BR':/(?:pasta|arquivo|mensagem|erro|aviso) $/,fr:/(?:dossier|fichier|message|erreur|avertissement) $/,it:/(?:cartella|file|messaggio|errore|avviso) $/,pl:/(?:folder\p{L}*|plik\p{L}*|komunikat\p{L}*|błąd|ostrzeżenie) $/u,ru:/(?:папк\p{L}*|файл\p{L}*|сообщени\p{L}*|ошибк\p{L}*|предупреждени\p{L}*) $/u,ja:/(?:フォルダー|ファイル|メッセージ|エラー|警告) ?$/,'zh-CN':/(?:文件夹|文件|消息|错误|警告) ?$/}
 const THETEXT={de:/^(?:der|den|dem|des) Text(?:s|es)? /,es:/^el texto /,'pt-BR':/^o texto /,fr:/^le texte /,it:/^il testo /,pl:/^tekst\p{L}* /u,ru:/^текст\p{L}* /u,ja:/^文字列 ?/,'zh-CN':/^文本 ?/}
 const inside=(lang,text)=>/^[(（].*[)）]$/s.test(text)&&!outside(text,', ').length&&!outside(text,'、').length?text:lang==='ja'||lang==='zh-CN'?'（'+text+'）':'('+text+')'
 // "takes nothing": most languages say it with "not".
 const NOTHING={
  es:[/(^|[\s(])([Rr]ecibe|[Dd]evuelve|[Dd]a) $/,/^nada$/,(p,v)=>[(/^\p{Lu}/u.test(v)?'No ':'no ')+v.toLowerCase()+' ','nada']],
  'pt-BR':[/(^|[\s(])([Rr]ecebe|[Dd]evolve|[Dd]á) $/,/^nada$/,(p,v)=>[(/^\p{Lu}/u.test(v)?'Não ':'não ')+v.toLowerCase()+' ','nada']],
  it:[/(^|[\s(])([Rr]iceve|[Rr]estituisce|[Dd]à) $/,/^niente$/,(p,v)=>[(/^\p{Lu}/u.test(v)?'Non ':'non ')+v.toLowerCase()+' ','niente']],
  fr:[/(^|[\s(])([Rr]eçoit|[Rr]end|[Dd]onne) $/,/^rien$/,(p,v)=>[(/^\p{Lu}/u.test(v)?'Ne ':'ne ')+v.toLowerCase()+' ','rien']],
  pl:[/(^|[\s(])([Pp]rzyjmuje|[Zz]wraca|[Dd]aje|[Oo]trzymuje) $/,/^nic$/,(p,v)=>[(/^\p{Lu}/u.test(v)?'Nic nie ':'nic nie ')+v.toLowerCase(),'']],
  ru:[/(^|[\s(])([Пп]ринимает|[Вв]озвращает|[Дд]аёт|[Пп]олучает) $/,/^ничего$/,(p,v)=>[(/^\p{Lu}/u.test(v)?'Ничего не ':'ничего не ')+v.toLowerCase(),'']],
  'zh-CN':[/()(接收|返回|得到) ?$/,/^无$/,(p,v)=>[v==='接收'?'不接收任何值':'不'+v+'任何值','']]
 }
 // A comparison with a name of several words: "written 等于 sample count".
 const COMPARED=/(?:大于|小于|等于|至少为|至多为) ?[^，。（）]+$/
 const CONDITION=/(?:(?:大于|小于|等于|至少为|至多为) ?\S+|(?:已设置|未设置|为空|不为空|为真|不为真|为假|存在|不存在| 中)|以[^，]*(?:开头|结尾))$/
 // Between Chinese or Japanese writing and names, numbers or quoted text stands a space.
 const HAN=/[\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Han}ー々]/u,WEST=/[\p{Script=Latin}\p{N}"$%@#_<\uE000-\uF8FF]/u
 const spaced=(a,b)=>a&&b&&(HAN.test(a.slice(-1))&&WEST.test(b[0])||WEST.test(a.slice(-1))&&HAN.test(b[0]))?a+' ':a

 // ---- Where two parts meet
 const CONTRACT={
  es:[[/(^|[\s(])(de|a) $/i,/^el (?!\{)/,(a,b)=>[a.slice(0,-1),b.slice(1)]]],
  'pt-BR':[[/(^|[\s(])(de|em|a|por) $/i,/^(o|a|os|as) /,(a,b,p,q)=>{const word=p.toLowerCase()==='a'&&q[0]==='a'?'à'+q.slice(1):({de:'d',em:'n',a:'a',por:'pel'})[p.toLowerCase()]+q;return [a.slice(0,-p.length-1)+(p[0]===p[0].toUpperCase()?word[0].toUpperCase()+word.slice(1):word),b.slice(q.length)]}],
   [/(^|[\s(])(de|em) $/i,/^(est[ea]s?|ess[ea]s?|isto|isso|aquel[ea]s?|aquilo|el[ea]s?) /,(a,b,p)=>[a.slice(0,-p.length-1)+({de:'d',em:'n'})[p.toLowerCase()],b]]],
  fr:[[/(^|[\s(’])(de|à) $/i,/^(le|les) /,(a,b,p,q)=>[a.slice(0,-p.length-1),(p.toLowerCase()==='de'?(q==='le'?'du':'des'):(q==='le'?'au':'aux'))+b.slice(q.length)]],
   [/(^|[\s(])(de|que|jusque|lorsque|puisque) $/i,/^[aeiouyéèêàâîôûh]\p{L}*[ ’']/iu,(a,b)=>[a.slice(0,-2)+'’',b]],[/(^|[\s(])si $/i,/^ils? /,(a,b)=>[a.slice(0,-2)+'’',b]]],
  it:[[/(^|[\s(])(di|a|da|in|su) $/i,/^(il |lo |la |i |gli |le |l’)/,(a,b,p,q)=>{const root={di:'de',a:'a',da:'da',in:'ne',su:'su'}[p.toLowerCase()],art=q.trim();const tail={il:'l ',lo:'llo ',la:'lla ',i:'i ',gli:'gli ',le:'lle ','l’':'ll’'}[art];const head=a.slice(0,-p.length-1),word=root+tail;return [head+(p[0]===p[0].toUpperCase()?word[0].toUpperCase()+word.slice(1):word),b.slice(q.length)]}]],
  de:[[/(^|[\s(])(in|an|zu|von|bei) $/i,/^(dem|der|das) /,(a,b,p,q)=>{const s={'in dem':'im','an dem':'am','zu dem':'zum','zu der':'zur','von dem':'vom','bei dem':'beim','in das':'ins'}[p.toLowerCase()+' '+q];return s?[a.slice(0,-p.length-1)+(p[0]===p[0].toUpperCase()?s[0].toUpperCase()+s.slice(1):s),b.slice(q.length)]:[a,b]}]],
  ru:[[/(^|[\s(])с $/i,/^(?:[сзшж][бвгджзклмнпрстфхцчшщ]|вс|мн)/,(a,b)=>[a.slice(0,-1)+'о ',b]],[/(^|[\s(])в $/i,/^[вф][бвгджзклмнпрстфхцчшщ]/,(a,b)=>[a.slice(0,-1)+'о ',b]],[/(^|[\s(])к $/i,/^(?:вс|вт|мн)/,(a,b)=>[a.slice(0,-1)+'о ',b]],[/(^|[\s(])о $/i,/^[аэиоу]/,(a,b)=>[a.slice(0,-1)+'б ',b]]],
  pl:[[/(^|[\s(])z $/i,/^(?:[szśźż][bcćdfghjklłmnńprsśtwzźż]|ws|wz)/,(a,b)=>[a.slice(0,-1)+'e ',b]],[/(^|[\s(])w $/i,/^[wf][bcćdfghjklłmnńprsśtwzźż]/,(a,b)=>[a.slice(0,-1)+'e ',b]]]
 }
 // "Set x to the value 5", but "Set x to the number of lines": the extra word only stands before a bare value.
 const VALUE={es:/(?: el valor) $/,'pt-BR':/(?: o valor) $/,fr:/(?: la valeur) $/,it:/(?: il valore) $/,ru:/(?: значение) $/}
 const ARTICLE={es:/^(?:el|la|los|las|un|una|lo|cada|todos?|todas?) /,'pt-BR':/^(?:o|a|os|as|um|uma|cada|todos?|todas?) /,fr:/^(?:le |la |les |l’|un |une |ce |chaque |tou[ts] |toutes )/,it:/^(?:il |lo |la |i |gli |le |l’|un |una |un’|uno |ciò |ogni |tutt[oei] )/,ru:/^\(*(?!минус |плюс |не )\p{Ll}/u}
 const EAST=/[\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Han}ー々〆、。，；：！？（）「」『』【】《》“”]/u
 const CLAUSE=/(?:[るたいうくすつぬむぐぶだ])$/u
 const put=(lang,out,value,own,after)=>{
  if(own||!value)return [out,value]
  if(lang==='ja'||lang==='zh-CN')return [/ $/.test(out)&&EAST.test(out.slice(-2,-1))&&EAST.test(value[0])?out.slice(0,-1):out,value]
  for(const [a,b,change] of CONTRACT[lang]||[]){
   const m=out.match(a),n=value.match(b)
   if(m&&n)return change(out,value,m[2],n[1])
  }
  return [out,value]
 }
 // parts: the slots in the order they stand in the text, each {text, start, end}: whether it starts and ends with the
 // source's own text; raw: all of it is. forms: the form each slot stands in.
 function join(lang,text,parts,forms=[]){
  let out='',from=0,k=0
  const east=lang==='ja'||lang==='zh-CN',at=[...text.matchAll(SLOT)]
  const between=(next,last)=>{
   const prev=parts[k-1]
   if(!prev)return next
   if(east){
    if(out.endsWith('）')&&/^ /.test(next)&&HAN.test(next[1]||''))next=next.slice(1)
    if(!prev.end&&/^ /.test(next)&&EAST.test(out.slice(-1))&&(next.length===1||EAST.test(next[1])))next=next.slice(1)
    if(lang==='ja'){
     if(/^ ?と $/.test(next)&&/場合は [^、。]*$/.test(prev.text))next='、'
     ;[out,next]=link(out,next,prev)
    }
    else{
     const comma=prev.raw?undefined:outside(prev.text,'，')[0]
     if(comma!==undefined&&/^ ?\p{Script=Han}/u.test(next)&&!/^ ?(?:和|或|并|而|且|则)/.test(next)&&out.endsWith(prev.text)){out=out.slice(0,out.length-prev.text.length).replace(/(?<=\p{Script=Han}) $/u,'')+'（'+prev.text+'）';next=next.trimStart()}
     if(next==='、'&&/设为|更改|删除|添加|可以|必须|仅限|单元格|带有/.test(prev.text))next='，'
     if(/^ ?和 ?$/.test(next)&&/(?:设置|为空|为真|为假|大于|小于|等于|不为|中|存在)[^，]*$/.test(prev.text)&&(CONDITION.test(prev.text)||COMPARED.test(prev.text)&&COMPARED.test(parts[k]?.text||'')))next=(prev.end?' ':'')+'且'+(next.endsWith(' ')?' ':'')
     next=next.replace(/^ ?和 $/,()=>/(?:则为|则)[^，。]*$/.test(prev.text)?'，':next)
    }
   }else{
    next=agree(lang,text.slice(0,at[k-1].index),prev,forms[k-1]||'',next)
    if(closes(lang,prev,next))next=','+next
   }
   if(last&&next){const moved=behind(lang,out,prev,next);if(moved!==null){out=moved;return ''}}
   if(east)out=spaced(out,next)
   return next
  }
  for(const m of at){
   const part=parts[k]
   let gap=text.slice(from,m.index)
   gap=between(gap,false)
   out+=gap
   k++
   from=m.index+m[0].length
   if(!part){out+=m[0];continue}
   if(!part.start){
    if(VALUE[lang]?.test(gap)&&ARTICLE[lang].test(part.text.replace(/^\(+/,'')))out=out.replace(VALUE[lang],' ')
    if(lang==='ru'&&/(?<!этого) объекта $/.test(gap)||lang==='pl'&&/(?<!tego) obiektu $/.test(gap))out=out.replace(/ \S+ $/,' ')
    if(CASE[lang]?.test(out)&&DESCRIBED[lang].test(part.text))out=out.trimEnd()+(lang==='fr'?' : ':lang==='zh-CN'?'：':': ')
    let bracketed=null
    if(TEXT[lang]?.test(out)&&DESCRIBED[lang].test(part.text))bracketed=inside(lang,part.text)
    else if(NAMED[lang]?.test(out)&&THETEXT[lang].test(part.text))bracketed=inside(lang,part.text.replace(THETEXT[lang],''))
    if(bracketed!==null){out=(east?out.trimEnd():out)+bracketed;continue}
    const no=NOTHING[lang],said=no&&no[1].test(part.text)&&out.match(no[0])
    if(said){const [head,rest]=no[2](said[1],said[2]);out=out.slice(0,said.index)+said[1]+head+rest;continue}
   }
   if(east)out=spaced(out,part.text)
   const [a,b]=put(lang,out,part.text,part.start)
   out=a+b
  }
  const tail=between(text.slice(from),true)
  return out+tail
 }
 // Japanese: "空の場合" but "開けなかった場合", "3 より大きくなるまで", and clauses are linked with かつ, not with と or および.
 // A remark in brackets after the clause does not count: "大きい（…）場合".
 const ends=text=>text.replace(/（[^（）]*(?:（[^（）]*）[^（）]*)*）$/,'')
 const linked=text=>CLAUSE.test(text)||/ が .*(?:真|偽|空|負|同じ|未設定|済み|なし|null)$/.test(text)
 function link(out,gap,part){
  const text=ends(part.text)
  if(part.end||!linked(text))return [out,gap]
  if(/^ ?(?:になる)?まで(?:続ける|待つ|繰り返|、)/.test(gap)){
   const till=t=>CLAUSE.test(t)?t.replace(/した$/,'する').replace(/しい$/,'しくなる').replace(/きい$/,'きくなる').replace(/さい$/,'さくなる').replace(/ない$|なかった$/,'なくなる').replace(/(?<=[っいん]|[しきぎちりびみえけせてねべめれ])[ただ]$/,x=>x+'とき'):t+'になる'
   return [out.slice(0,out.length-part.text.length)+till(text)+part.text.slice(text.length),gap.replace(/^ ?(?:になる)?/,'')]
  }
  gap=gap.replace(/^ ?(?:および|と) ?$/,'、かつ ').replace(/^ ?または ?$/,'、または ')
  if(/^ ?(?:の|となる|でない|でなければ|が成|になる)?(?:場合|とき|間|限り|なら)/.test(gap)||/^ ?(?:でない|でなければ|が成)/.test(gap))out=out.slice(0,out.length-part.text.length)+part.text.replace(/^([^（）、。]*?) は /,'$1 が ')
  if(!CLAUSE.test(text))return [out,gap]
  return [out,gap.replace(/^ ?の(?=場合|とき|間(?:繰り返|[、。]|$))/,'').replace(/^ ?でない限り/,'場合を除き').replace(/^ ?でない間/,'のではない間').replace(/^ ?でなければ/,'のでなければ').replace(/^ ?が成り立つ/,'').replace(/^ ?が成り立てば/,'なら').replace(/^ ?となる(?=項目|もの|行|要素|値)/,'').replace(/^ ?が成(?=功|否)/,'処理が成')]
 }
 return {shape,join,slots:text=>[...text.matchAll(SLOT)].map(m=>Number(m[1]))}
})()
