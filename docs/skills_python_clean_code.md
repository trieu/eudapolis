# AI Coding Skills: Python Clean Code Principles

This document outlines the core coding skills and standards required for generating clean, maintainable, and efficient Python code. These principles ensure that code is readable by humans, scalable for teams, and free of technical debt.

## Core Philosophy
1. **Readability:** Immediate team comprehension.
2. **Maintainability:** Effortless future modifications.
3. **Efficiency:** Zero technical debt over time.

---

## Section 1: Naming Conventions

### 1. Word Boundaries
Always use `snake_case` for variables and functions, not `camelCase`.
```python
# ❌ Avoid (camelCase)
firstName = "John"
isEmployed = True

# ✅ Preferred (snake_case)
first_name = "John"
is_employed = True
```

### 2. Exhibit Intent
Variables must explain their exact purpose instantly without requiring comments.
```python
# ❌ Avoid (Blind variables)
i = 0
loc = "New York"

# ✅ Preferred (Explicit meaning)
user_count = 0
destination = "New York"
```

### 3. Avoid Confusing Names
Vague terminology forces developers to guess the data structure.
```python
# ❌ Avoid (Vague)
temp = x + y
userf = "John"

# ✅ Preferred (Precise)
total_sum = x + y
user_first_name = "John"
```

### 4. No Abbreviations
Never shorten words. Storage is cheap, confusion is expensive.
```python
# ❌ Avoid 
usr = "John Doe"
DoB = "1990-01-01"

# ✅ Preferred 
user_name = "John Doe"
date_of_birth = "1990-01-01"
```

### 5. Class Naming
Classes represent tangible entities. Use `PascalCase` nouns, not single letters or verbs.
```python
# ❌ Avoid (Single Letter / Action)
class R: pass
class Calculate: pass

# ✅ Preferred (PascalCase Nouns)
class Rectangle: pass
class UserAccount: pass
```

### 6. Method Naming
Functions and methods perform specific tasks. They must be action verbs.
```python
# ❌ Avoid (Noun as a method)
def object_location(entity): pass

# ✅ Preferred (Action verb)
def calculate_location(entity): pass
```

### 7. Consistent Vocabulary
Pick one word for a concept and stick with it across all classes.
```python
# ❌ Avoid (Synonyms)
def calculate_salary(): pass
def compute_pay(): pass

# ✅ Preferred (Strict Uniformity)
def calculate_salary(): pass
# Use 'calculate_salary' everywhere.
```

---

## Section 2: PEP 8 Standards

### 8. Indentation
Strictly use 4 spaces per indentation level. Never mix tabs and spaces.
```python
# ❌ Avoid (Irregular)
if True:
  print("2 spaces")

# ✅ Preferred (4 spaces)
if True:
    print("4 spaces")
```

### 9. Line Length Cap
Limit lines to 79 characters. Break long expressions cleanly.
```python
# ❌ Avoid (Horizontal Scroll)
long_string = "This is a very long variable name that exceeds the 79 char limit"

# ✅ Preferred (Line Breaks)
long_string = (
    "This is a very long variable "
    "that fits within limits"
)
```

### 10. Operator Whitespace
Provide breathing room around mathematical and assignment operators.
```python
# ❌ Avoid 
total=price+tax

# ✅ Preferred 
total = price + tax
```

---

## Section 3: Effective Comments

### 11. Avoid Redundancy
Do not state the obvious. Trust the code to explain *what* it is doing.
```python
# ❌ Avoid 
# Loop through names
for name in names:
    # Print the name
    print(name)

# ✅ Preferred 
for name in names:
    print(name)
```

### 12. Explain the "Why", Not the "What"
Comments should explain business logic, context, or edge-case reasoning.
```python
# ❌ Avoid (Describing the 'What')
# Check if string is empty
if len(input_data) == 0: pass

# ✅ Preferred (Describing the Context)
# Prevent API rejection state
if len(input_data) == 0: pass
```

### 13. Docstrings
Structure public API documentation to include Args and Returns.
```python
# ✅ Preferred
def sum_list(numbers):
    """
    Calculate the sum of a list.
    Args:
        numbers: List to be summed.
    Returns:
        The total sum.
    """
    pass
```

### 14. Type Hints
Catch type errors before execution and improve IDE autocompletion.
```python
from typing import List

# ✅ Preferred (Explicit types)
def sum_list(numbers: List[int]) -> int:
    result = 0
    for num in numbers:
        result += num
    return result
```

---

## Section 4: Writing Functions

### 15. Clear Function Names
Function names should clearly state their output or action.
```python
# ❌ Avoid (Cryptic)
def calc_avg(num_list): pass

# ✅ Preferred (Descriptive)
def calculate_average(numbers): pass
```

### 16. Limit Parameters
Functions with too many parameters are untestable. Group related variables.
```python
# ❌ Avoid (Overloaded)
def get_user(name, email, phone, city, state): pass

# ✅ Preferred (Grouped Data)
def get_user(user_details_dict): pass
# or
def get_user(name, **kwargs): pass
```

### 17. Keep Functions Short
One function equals one clear responsibility. Never mix multiple tasks.
```python
# ❌ Avoid (Does two things)
def fetch_and_parse_data(): pass

# ✅ Preferred (Separated concerns)
def fetch_data(): pass
def parse_data(raw_data): pass
```

### 18. Avoid Global Variables
Global variables introduce mutation risks. Rely on pure functions.
```python
# ❌ Avoid (Mutation Risk)
x = 0
def increment():
    global x
    x += 1

# ✅ Preferred (Pure Functions)
def increment(value):
    return value + 1
x = increment(0)
```

---

## Section 5: Writing Classes

### 19. Single Responsibility Principle (SRP)
A class should have only one reason to change.
```python
# ✅ Preferred (Focused tightly on one concept)
class Car:
    def __init__(self, make):
        self.make = make
        self.speed = 0
        
    def start(self): pass
    def stop(self): pass
```

### 20. Limit Methods
God-classes are unmaintainable. Extract distinct behaviors into separate classes.
```python
# ❌ Avoid (God-Class)
class User:
    def create_account(self): pass
    def send_email(self): pass # Should be EmailService
    def generate_pdf(self): pass # Should be ReportService
```

### 21. Use Inheritance
Extract shared logic to parent classes to avoid duplicating core structures.
```python
# ❌ Avoid (Duplicated Base)
class Circle:
    def __init__(self, x, y):
        self.x = x
        self.y = y

# ✅ Preferred (Shared Parent)
class Shape:
    def __init__(self, x, y):
        self.x = x
        self.y = y

class Circle(Shape):
    pass
```

---

## Section 6: Don't Repeat Yourself (DRY)

### 22. Extract Common Code
Identify repeated code blocks and extract them into reusable callers.
```python
# ❌ Avoid (Repeated Loop)
def calc_sum(nums):
    t = 0
    for n in nums: t += n
    return t

def calc_avg(nums):
    t = 0
    for n in nums: t += n
    return t / len(nums)

# ✅ Preferred (Reusable Caller)
def calc_sum(nums):
    return sum(nums)

def calc_avg(nums):
    return sum(nums) / len(nums)
```

### 23. Polymorphism for DRY
Define interface shells in parent classes and implement details in children.
```python
# ✅ Preferred
class Shape:
    def area(self): pass

class Circle(Shape):
    def area(self):
        return 3.14 * self.radius ** 2
```

---

## Section 7: Handling Errors

### 24. The try-except Block
Catch explicit errors. Never use bare exceptions.
```python
# ✅ Preferred
try:
    y = 1 / x
except ZeroDivisionError:
    print("You cannot divide by zero.")
except ValueError:
    print("Invalid number format.")
```

### 25. The finally Block
Always executes. Crucial for resource cleanup.
```python
# ✅ Preferred
try:
    db = connect()
    process_data(db)
except ConnectionError:
    print("Failed to connect.")
finally:
    db.close() # Always happens
```

### 26. Raising Exceptions
Don't fail silently. Raise explicit exceptions when parameters are invalid.
```python
# ❌ Avoid (Silent Failure)
def divide(x, y):
    if y == 0: return None 
    return x / y

# ✅ Preferred (Explicit Raise)
def divide(x, y):
    if y == 0:
        raise ValueError("Cannot divide by zero")
    return x / y
```

### 27. Assertions
Validate internal assumptions before proceeding with execution.
```python
# ✅ Preferred
def process_discount(price):
    assert price > 0, "Price must be positive"
    return price * 0.9
```

---

## Section 8: Testing Code

### 28. Unit Testing
Ensure functionality mathematically to catch bugs early.
```python
# ✅ Preferred
import unittest

def add(a, b): return a + b

class TestAddNumbers(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
        self.assertEqual(add(-1, 1), 0)
```

---

## Section 9: Refactoring

### 29. Extract Method
Break large blocks of logic into smaller, delegated methods.
```python
# ❌ Avoid (Block Logic)
def print_avg(a, b, c):
    total = a + b + c
    avg = total / 3
    print(avg)

# ✅ Preferred (Delegated Logic)
def print_avg(a, b, c):
    avg = calc_total(a, b, c) / 3
    print(avg)

def calc_total(a, b, c):
    return a + b + c
```

### 30. Replace Magic Numbers
Do not hard-code arbitrary numbers. Use named constants.
```python
# ❌ Avoid (Hard-coded)
def interest(p, r, t):
    # What is 100?
    return (p * r * t) / 100

# ✅ Preferred (Symbolic Constants)
RATE_DIVISOR = 100

def interest(p, r, t):
    return (p * r * t) / RATE_DIVISOR
```