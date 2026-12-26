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
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

static const NSUInteger kShelfLimit = 40;

typedef NS_ENUM(NSInteger, TeaKind) { TeaKindGreen, TeaKindBlack = 5 };

typedef void (^SaleHandler)(double total);

/** Keeps what the shop sells. */
@interface Shop : NSObject <NSCopying>
@property (nonatomic, copy) NSString *owner;
@property (nonatomic, strong, readonly) NSMutableDictionary *stock;
@property (nonatomic, assign) double total;
- (instancetype)initWithOwner:(NSString *)owner;
- (void)add:(NSString *)name count:(NSInteger)count;
- (BOOL)sell:(NSString *)name handler:(nullable SaleHandler)handler;
@end

@implementation Shop

- (instancetype)initWithOwner:(NSString *)owner {
    if (self = [super init]) {
        _owner = [owner copy];
        _stock = [NSMutableDictionary dictionary];
    }
    return self;
}

/** Puts things on the shelf. */
- (void)add:(NSString *)name count:(NSInteger)count {
    NSParameterAssert(count > 0);
    if (name.length == 0 || self.stock.count >= kShelfLimit) {
        NSLog(@"no room for %@", name);
        return;
    }
    NSInteger have = [self.stock[name] integerValue];
    self.stock[name] = @(have + count);
}

- (BOOL)sell:(NSString *)name handler:(nullable SaleHandler)handler {
    NSNumber *have = [self.stock objectForKey:name];
    if (have == nil || have.integerValue == 0) {
        return NO;
    }
    [self.stock setObject:@(have.integerValue - 1) forKey:name];
    self.total += 2.5;
    if (handler != nil) {
        handler(self.total);
    }
    return YES;
}

- (void)save:(NSString *)path {
    NSError *error = nil;
    NSString *text = [NSString stringWithFormat:@"%@ has %lu teas", self.owner, self.stock.count];
    if (![text writeToFile:path atomically:YES encoding:NSUTF8StringEncoding error:&error]) {
        NSLog(@"could not save: %@", error.localizedDescription);
    }
}

@end

NS_ASSUME_NONNULL_END

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        Shop *shop = [[Shop alloc] initWithOwner:@"Randy"];
        NSArray *names = @[@"mint", @"sage"];
        for (NSString *name in names) {
            [shop add:name count:3];
        }
        __weak Shop *weakShop = shop;
        [shop sell:@"mint" handler:^(double total) {
            NSLog(@"sold, %f so far", total);
            [weakShop save:@"stock.txt"];
        }];
        switch (argc) {
            case 1:
                puts("done");
                break;
            default:
                puts("extra words ignored");
        }
        @try {
            [shop add:@"rooibos" count:argc];
        } @catch (NSException *problem) {
            NSLog(@"failed: %@", problem.reason);
            return 1;
        } @finally {
            [shop save:@"stock.txt"];
        }
    }
    return 0;
}
