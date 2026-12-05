"""Utility helpers for the sample project."""


def flatten(nested_list):
    """Flatten a nested list."""
    result = []
    for item in nested_list:
        if isinstance(item, list):
            result.extend(flatten(item))
        else:
            result.append(item)
    return result


def fibonacci(n):
    """Return the nth Fibonacci number."""
    if n <= 0:
        return 0
    elif n == 1:
        return 1
    else:
        return fibonacci(n - 1) + fibonacci(n - 2)


# Missing type annotations intentionally
def process_data(data, threshold, flag):
    if flag:
        filtered = [x for x in data if x > threshold]
        if len(filtered) > 10:
            return filtered[:10]
        return filtered
    else:
        return data

# Extra test comment
