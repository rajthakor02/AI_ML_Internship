# Shopping Bill Using *args

def shopping_bill(*prices, discount=0):
    total = sum(prices)
    discount_amount = total * (discount / 100)
    final_total = total - discount_amount
    print("Items: ", len(prices))
    print("Total bill: ", total)
    print("With 10% discount: ", final_total)

    return total

shopping_bill(45,465,13,64,496,613,643,4612, discount = 10)