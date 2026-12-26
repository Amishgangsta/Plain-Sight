% ============================================================
% ORIGINAL SOFTWARE
%
% Creator: Randy Vickers
% Software Architect: Randy Vickers
% Copyright (c) 2026 Randy Vickers
%
% License: MIT (see the LICENSE file)
% PlainSight is distributed under the MIT License, permitting use,
% modification, redistribution, and commercial application, subject to
% preservation of the original copyright and license notices.
% ============================================================

%% A small tea shop: stock, sales and a daily log
clear; clc;
prices = [2.5 3.0 4.25];
names = {'green', 'black', 'mint'};
stock = struct('count', zeros(1, 3), 'sold', 0);
stock.count(:) = 10;
log_file = 'sales.log';

%% Sell some tea
orders = [1 2 2 3 1];
total = 0;
for k = 1:numel(orders)
    tea = orders(k);
    if stock.count(tea) == 0
        warning('shop:empty', 'No %s left', names{tea});
        continue
    end
    stock = sell(stock, tea);
    total = total + prices(tea);
end

fprintf('Sold %d cups for %.2f\n', stock.sold, total);
report(names, stock.count);
save_total(log_file, total)

%% Draw what is left
figure;
plot(stock.count, 'o-');
title('Tea left');
xlabel('Kind of tea');
grid on

with_tax = @(x) x * 1.19;
taxed = with_tax(prices);
[best, where] = max(taxed);
disp(['Most expensive: ' names{where}]);

function stock = sell(stock, tea)
% Take one cup of a tea out of the stock.
    stock.count(tea) = stock.count(tea) - 1;
    stock.sold = stock.sold + 1;
end

function report(names, counts)
    low = names(counts < 3);
    if isempty(low)
        disp('Enough of everything');
    else
        fprintf('Running low: %s\n', strjoin(low, ', '));
    end
    switch numel(low)
        case 0
            state = 'fine';
        case {1, 2}
            state = 'order soon';
        otherwise
            state = 'order now';
    end
    disp(state)
end

function save_total(file, total)
% Add the total of the day to a file.
    try
        fid = fopen(file, 'a');
        if fid == -1
            error('shop:file', 'Cannot open %s', file);
        end
        fprintf(fid, '%.2f\n', total);
        fclose(fid);
    catch problem
        disp(problem.message);
        return
    end
end
