// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title Silk (SLK) Interim ERC-20 Token
 * @notice Fixed supply of 1,000,000,000 SLK (8 decimals = 10^17 uslk).
 *         Zero post-genesis minting. Designed for 1:1 migration to silk-mainnet-1.
 */
contract SilkToken {
    string public constant name = "Silk";
    string public constant symbol = "SLK";
    uint8 public constant decimals = 8;
    uint256 public constant MAX_SUPPLY = 1_000_000_000 * (10 ** uint256(decimals));

    uint256 public totalSupply;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner, address indexed spender, uint256 value);
    event Burn(address indexed from, uint256 value);

    constructor(
        address ecosystemVault,
        address liquidityVault,
        address stakingVault,
        address treasuryVault,
        address seedInvestorVault
    ) {
        require(
            ecosystemVault != address(0) &&
            liquidityVault != address(0) &&
            stakingVault != address(0) &&
            treasuryVault != address(0) &&
            seedInvestorVault != address(0),
            "SilkToken: zero vault address"
        );

        _mint(ecosystemVault,    350_000_000 * 10 ** 8); // 35% Ecosystem, Campus & Sovereign Grants
        _mint(liquidityVault,    250_000_000 * 10 ** 8); // 25% Public Liquidity (SLK/XAU) & Market Making
        _mint(stakingVault,      200_000_000 * 10 ** 8); // 20% Validator Staking Rewards Vault
        _mint(treasuryVault,     120_000_000 * 10 ** 8); // 12% Core Protocol Treasury (4-yr vest)
        _mint(seedInvestorVault,  80_000_000 * 10 ** 8); //  8% Seed & Strategic Investors (3-yr vest)
        require(totalSupply == MAX_SUPPLY, "SilkToken: supply invariant mismatch");
    }

    function _mint(address to, uint256 value) internal {
        totalSupply += value;
        balanceOf[to] += value;
        emit Transfer(address(0), to, value);
    }

    function transfer(address to, uint256 value) external returns (bool) {
        return _transfer(msg.sender, to, value);
    }

    function approve(address spender, uint256 value) external returns (bool) {
        allowance[msg.sender][spender] = value;
        emit Approval(msg.sender, spender, value);
        return true;
    }

    function transferFrom(address from, address to, uint256 value) external returns (bool) {
        uint256 allowed = allowance[from][msg.sender];
        require(allowed >= value, "SilkToken: insufficient allowance");
        if (allowed != type(uint256).max) {
            allowance[from][msg.sender] = allowed - value;
        }
        return _transfer(from, to, value);
    }

    function burn(uint256 value) external returns (bool) {
        require(balanceOf[msg.sender] >= value, "SilkToken: insufficient balance");
        balanceOf[msg.sender] -= value;
        totalSupply -= value;
        emit Burn(msg.sender, value);
        emit Transfer(msg.sender, address(0), value);
        return true;
    }

    function _transfer(address from, address to, uint256 value) internal returns (bool) {
        require(to != address(0), "SilkToken: transfer to zero address");
        require(balanceOf[from] >= value, "SilkToken: insufficient balance");
        balanceOf[from] -= value;
        balanceOf[to] += value;
        emit Transfer(from, to, value);
        return true;
    }
}
